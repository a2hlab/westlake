#!/usr/bin/env python3
"""Host test of the native settings read OHDataShareClient::querySetting (uimode, #37 R2 review N2).

The function text is taken from src/framework/app-bridge/contentprovider/jni/oh_datashare_client.cpp as it
is in the tree and compiled against mock OH datashare types whose return conventions follow OH 7.0.0.39
(datashare_business_error.h; ishared_result_set_proxy.cpp: a non-null ResultSet can carry an empty block;
datashare_result_set.cpp: GetRowCount / GoToFirstRow / GetString return codes, a NULL cell is E_OK with the
value untouched; GetDataType reads the cell type through the same lookup; IsColumnNull's CheckState also needs
the column names, datashare_abs_result_set.cpp GetColumnCount).  Every branch is driven (business error, no
ResultSet, GetRowCount error, 0 rows, negative count, GoToFirstRow error, GetDataType error, GetString error,
present, several rows, NULL cell -> SETTING_PRESENT_NULL also with unreadable column names, R-ADP-103) and every
non-null ResultSet must be closed.  A PRESENT read also reports the result's shape in detail (describeSettingRows: row
count, column names, each row's VALUE type, at most 8 rows; probe B 2026-11-18 found a NULL VALUE), and the
shape scenarios check that text while status and value stay as before.
--selftest-mutations applies native mutations; each must compile and fail a scenario (the program's own
"native branches: N failed" verdict with N > 0).  A mutant the toolchain does not build is NOCOMPILE, one that
crashes or gives no verdict is an ERROR; neither counts as detected and either fails the gate, as does a
survivor (one, "GetRowCount rc ignored", is equivalent to the original because count starts at -1 and is listed
as such).  The status constants come from the production header oh_datashare_client.h and must equal the
OhSettingRead constants that decode them in Java; a header mutant ("production constant changed to 4") must fail
that agreement.  --inject-tool-failure gives every mutant build a missing compiler (runner self-check: the run
must then fail with NOCOMPILE, not report kills).

Adapted from the #37 R2 reviewer's scratch/native_branch_test.py (session of REVIEW-pr37-r2-69150cab).
The JNI calls of nativeQuerySetting need a JVM and are not covered here; the row they copy is (settingResultRow).
Needs clang++ or g++ on PATH (skips with exit 0 and a SKIP line otherwise; --require-cxx or
--selftest-mutations makes that exit 3).  The JNI result row nativeQuerySetting hands to Java is built by
settingResultRow, compiled here too: every scenario checks it (the status Java decodes, a value only for
SETTING_PRESENT, a stored NULL as a Java null).
Run: python3 tool/tests/host_uimode_native_test.py [--selftest-mutations] [--require-cxx] [--inject-tool-failure]
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'src/framework/app-bridge/contentprovider/jni/oh_datashare_client.cpp'
HEADER = ROOT / 'src/framework/app-bridge/contentprovider/jni/oh_datashare_client.h'
JAVA_READ = ROOT / 'src/framework/app-bridge/contentprovider/java/OhSettingRead.java'
# Native statuses and the OhSettingRead constants that decode them across JNI; they must agree.
STATUS_PAIRS = [('SETTING_PRESENT', 'PRESENT'), ('SETTING_ABSENT', 'ABSENT'), ('SETTING_FAILED', 'FAILED'),
                ('SETTING_PRESENT_NULL', 'NATIVE_PRESENT_NULL')]


def statuses(header, java):
    """(failures, C++ declarations) for the status constants, as the production header defines them."""
    fails, decls = [], []
    for native, jname in STATUS_PAIRS:
        n = re.findall(r'static constexpr int %s = (-?\d+);' % native, header)
        j = re.findall(r'(?:\b|, )%s = (-?\d+)[,;]' % jname, java)
        if len(n) != 1 or len(j) != 1:
            fails.append('status %s / OhSettingRead.%s not found once (%d, %d)' % (native, jname, len(n), len(j)))
        elif n[0] != j[0]:
            fails.append('status %s = %s in oh_datashare_client.h but OhSettingRead.%s = %s'
                         % (native, n[0], jname, j[0]))
        else:
            decls.append('    static constexpr int %s = %s;' % (native, n[0]))
    return fails, '\n'.join(decls)

text = SRC.read_text()
m = re.search(r'int OHDataShareClient::querySetting\(.*?\n}\n', text, re.S)
h = re.search(r'static std::string describeSettingRows\(.*?\n}\n', text, re.S)
# The JNI result row (nativeQuerySetting's {status, value, detail}, has[i] false = Java null).
r = re.search(r'static void settingResultRow\(.*?\n}\n', text, re.S)
FUNC = h.group(0) + m.group(0) + r.group(0)

PRELUDE = r'''
#include <memory>
#include <mutex>
#include <string>
#include <vector>
#include <cstdio>
#include <cstdlib>
namespace OHOS {
struct Uri { std::string s; explicit Uri(const std::string& u) : s(u) {} };
namespace DataShare {
class DatashareBusinessError {      // verbatim semantics of OH 7.0.0.39 header
public:
    int GetCode() { return code_; }
    void SetCode(int c) { code_ = c; }
    std::string GetMessage() { return message_; }
private:
    int code_ = 0;
    std::string message_ = "";
};
enum class DataType { TYPE_NULL = 0, TYPE_INTEGER, TYPE_FLOAT, TYPE_STRING, TYPE_BLOB };   // result_set.h
struct DataSharePredicates {
    std::string col, val;
    DataSharePredicates* EqualTo(const std::string& c, const std::string& v) { col = c; val = v; return this; }
};
// scenario knobs
struct Scn {
    int bizCode = 0; bool nullRs = false;
    int rowRc = 0; int count = 1;
    int goRc = 0; int strRc = 0; bool nullCell = false; std::string cell = "1"; int typeRc = 0;
    int colRc = 0; std::vector<std::string> cols = {"VALUE"};
    std::vector<int> types;            // VALUE cell type per row (DataType); default STRING
    int badRow = -1; int gotoRc = 0;   // GoToRow(badRow) fails with gotoRc
};
static Scn g; static int g_closed = 0; static std::string g_lastKey;
struct DataShareResultSet {
    int GetRowCount(int& c) { if (g.rowRc != 0) return g.rowRc; c = g.count; return 0; }
    // A cursor over g.count rows of one column (index 0, the only projected one): GoToFirstRow / GoToRow move
    // it, GetString / GetDataType read the row under it, and any other column is an error (OH: E_ERROR).
    // Row 0 holds g.cell (NULL if g.nullCell); row i > 0 holds "row<i>" unless g.types marks it NULL.
    int pos = -1;
    int GoToFirstRow() { if (g.goRc != 0) return g.goRc; pos = 0; return 0; }
    bool cellNull() const {
        if (pos == 0) return g.nullCell;
        return pos < (int)g.types.size() && g.types[pos] == (int)DataType::TYPE_NULL;
    }
    int GetString(int col, std::string& v) {
        if (g.strRc != 0) return g.strRc;
        if (col != 0 || pos < 0 || pos >= g.count) return 1001;
        if (cellNull()) return 0;          // OH: CELL_UNIT_TYPE_NULL -> E_OK, value untouched
        v = pos == 0 ? g.cell : "row" + std::to_string(pos); return 0;
    }
    // OH: CheckState first counts the columns through GetAllColumnNames (GetColumnCount); unreadable names
    // leave the count 0 and the call fails with E_INVALID_COLUMN_INDEX.  Only a mutant uses it.
    int IsColumnNull(int col, bool& isNull) {
        std::vector<std::string> n;
        if (GetAllColumnNames(n) != 0 || col >= (int)n.size()) return 1005;
        if (col != 0 || pos < 0 || pos >= g.count) return 1001;
        isNull = cellNull(); return 0;
    }
    int Close() { g_closed++; return 0; }
    int GetAllColumnNames(std::vector<std::string>& n) { if (g.colRc != 0) return g.colRc; n = g.cols; return 0; }
    int GoToRow(int i) { if (i == g.badRow) return g.gotoRc; if (i < 0 || i >= g.count) return 1001; pos = i; return 0; }
    int GetDataType(int col, DataType& t) {
        if (g.typeRc != 0) return g.typeRc;
        if (col != 0 || pos < 0 || pos >= g.count) return 1001;
        t = (pos < (int)g.types.size()) ? (DataType)g.types[pos] : DataType::TYPE_STRING; return 0; }
};
struct Helper {
    std::shared_ptr<DataShareResultSet> Query(Uri& u, const DataSharePredicates& p,
            std::vector<std::string>& cols, DatashareBusinessError* e) {
        g_lastKey = p.col + "=" + p.val + " cols=" + (cols.empty() ? "" : cols[0]);
        if (e) e->SetCode(g.bizCode);
        if (g.nullRs) return nullptr;
        return std::make_shared<DataShareResultSet>();
    }
};
}}
struct OHDataShareClient {
@@STATUSES@@
    bool isNullM = false;   // only for the IsColumnNull mutant
    std::mutex mutex_;
    std::shared_ptr<OHOS::DataShare::Helper> helper_ = std::make_shared<OHOS::DataShare::Helper>();
    int querySetting(const std::string& uri, const std::string& key, std::string& value, std::string& detail);
};
'''

MAIN = r'''
using OHOS::DataShare::g; using OHOS::DataShare::Scn; using OHOS::DataShare::g_closed;
static int fails = 0;
static void run(const char* name, Scn s, int wantStatus, const char* wantValue, int wantClosed,
                const char* wantDetail = nullptr) {
    g = s; g_closed = 0;
    OHDataShareClient c; std::string v, d;
    int st = c.querySetting("datashare:///x?Proxy=true", "settings.uiappearance.darkmode_mode", v, d);
    bool ok = st == wantStatus && (wantValue == nullptr || v == wantValue) && g_closed == wantClosed
              && (wantDetail == nullptr || d == wantDetail);
    // What Java receives: the status the scenario expects, the value only for SETTING_PRESENT (a stored NULL
    // and every other outcome are a Java null), the detail as is.
    std::string row[3]; bool has[3] = {false, false, false};
    settingResultRow(st, v, d, row, has);
    bool present = wantStatus == OHDataShareClient::SETTING_PRESENT;
    bool jniOk = has[0] && row[0] == std::to_string(wantStatus) && has[1] == present
                 && (!present || row[1] == v) && has[2] && row[2] == d;
    ok = ok && jniOk;
    if (!ok) fails++;
    printf("%s  %-46s status=%d value='%s' closed=%d detail='%s' jni={%s,%s,..}\n", ok ? "PASS" : "FAIL",
           name, st, v.c_str(), g_closed, d.c_str(), row[0].c_str(), has[1] ? row[1].c_str() : "null");
}
int main() {
    const int P = OHDataShareClient::SETTING_PRESENT, A = OHDataShareClient::SETTING_ABSENT,
              F = OHDataShareClient::SETTING_FAILED, PN = OHDataShareClient::SETTING_PRESENT_NULL;
    Scn s;
    s = Scn(); s.bizCode = 401;                 run("business error, ResultSet returned", s, F, nullptr, 1);
    s = Scn(); s.bizCode = 401; s.nullRs = true; run("business error, no ResultSet", s, F, nullptr, 0);
    s = Scn(); s.nullRs = true;                 run("code 0, no ResultSet (silent proxy off / limiter)", s, F, nullptr, 0);
    s = Scn(); s.rowRc = -32;                   run("GetRowCount IPC error", s, F, nullptr, 1);
    s = Scn(); s.rowRc = 1001;                  run("GetRowCount reply error", s, F, nullptr, 1);
    s = Scn(); s.count = 0;                     run("0 rows -> ABSENT", s, A, nullptr, 1);
    s = Scn(); s.count = -1;                    run("negative count", s, F, nullptr, 1);
    s = Scn(); s.goRc = 1001;                   run("GoToFirstRow error (block null / OnGo fail)", s, F, nullptr, 1,
                                                    "GoToFirstRow rc=1001 (count 1)");
    s = Scn(); s.strRc = 1001;                  run("GetString error", s, F, nullptr, 1);
    s = Scn(); s.typeRc = 1001;                 run("GetDataType error", s, F, nullptr, 1, "GetDataType rc=1001");
    s = Scn();                                  run("row present", s, P, "1", 1, "rows=1 cols=VALUE types=STRING");
    s = Scn(); s.count = 3; s.cell = "2";       run("several rows -> first", s, P, "2", 1,
                                                    "rows=3 cols=VALUE types=STRING,STRING,STRING");
    s = Scn(); s.nullCell = true; s.types = {0}; run("NULL VALUE cell -> PRESENT_NULL (JNI value null)", s, PN, "", 1,
                                                    "rows=1 cols=VALUE types=NULL");
    s = Scn(); s.nullCell = true; s.types = {0}; s.strRc = 1001;
                                                run("NULL VALUE cell: GetString not consulted", s, PN, "", 1,
                                                    "rows=1 cols=VALUE types=NULL");
    s = Scn(); s.nullCell = true; s.types = {0}; s.colRc = 5;
                                                run("NULL VALUE cell, column names unreadable", s, PN, "", 1,
                                                    "rows=1 cols=rc5 types=NULL");
    // shape of a PRESENT read (probe B: which of "several rows" / "one NULL row" is it)
    s = Scn(); s.count = 2; s.nullCell = true; s.types = {0, 3};
                                                run("shape: NULL first row, STRING second", s, PN, "", 1,
                                                    "rows=2 cols=VALUE types=NULL,STRING");
    s = Scn(); s.types = {1};                   run("shape: INTEGER cell", s, P, "1", 1, "rows=1 cols=VALUE types=INTEGER");
    s = Scn(); s.count = 2; s.types = {2, 4};   run("shape: FLOAT and BLOB cells", s, P, "1", 1,
                                                    "rows=2 cols=VALUE types=FLOAT,BLOB");
    s = Scn(); s.count = 10;                    run("shape: 10 rows, 8 described", s, P, "1", 1,
                                                    "rows=10 cols=VALUE types=STRING,STRING,STRING,STRING,STRING,STRING,STRING,STRING,...");
    s = Scn(); s.colRc = 5;                     run("shape: column names unreadable", s, P, "1", 1,
                                                    "rows=1 cols=rc5 types=STRING");
    s = Scn(); s.cols = {"KEYWORD", "VALUE"};   run("shape: extra column reported", s, P, "1", 1,
                                                    "rows=1 cols=KEYWORD,VALUE types=STRING");
    s = Scn(); s.count = 3; s.badRow = 1; s.gotoRc = 1001;
                                                run("shape: GoToRow error on row 1, still PRESENT", s, P, "1", 1,
                                                    "rows=3 cols=VALUE types=STRING,rc1001,STRING");
    printf("query: %s\n", OHOS::DataShare::g_lastKey.c_str());
    printf("native branches: %d failed\n", fails);
    return fails ? 1 : 0;
}
'''

MUTS = [
    ('ignore business error', 'if (error.GetCode() != 0) {', 'if (false) {'),
    ('null ResultSet -> ABSENT', 'detail = "no ResultSet";\n        return SETTING_FAILED;',
     'detail = "no ResultSet";\n        return SETTING_ABSENT;'),
    ('GetRowCount rc ignored (equivalent: count starts at -1)', 'int rc = resultSet->GetRowCount(count);\n    if (rc != 0) {',
     'int rc = resultSet->GetRowCount(count);\n    if (false) {'),
    ('count<=0 -> ABSENT', '} else if (count == 0) {', '} else if (count <= 0) {'),
    ('GoToFirstRow rc ignored', '} else if ((rc = resultSet->GoToFirstRow()) != 0) {',
     '} else if ((rc = resultSet->GoToFirstRow()) != 0 && false) {'),
    ('GoToFirstRow error -> ABSENT', 'detail = "GoToFirstRow rc="', 'status = SETTING_ABSENT; detail = "GoToFirstRow rc="'),
    ('GetString rc ignored', '} else if ((rc = resultSet->GetString(0, value)) != 0) {',
     '} else if ((rc = resultSet->GetString(0, value)) != 0 && false) {'),
    ('NULL cell read as a string', '    } else if (cellType == OHOS::DataShare::DataType::TYPE_NULL) {\n',
     '    } else if (false) {\n'),
    ('GetDataType rc ignored', '} else if ((rc = resultSet->GetDataType(0, cellType)) != 0) {',
     '} else if ((rc = resultSet->GetDataType(0, cellType)) != 0 && false) {'),
    ('NULL check through IsColumnNull (needs column names)',
     '    } else if ((rc = resultSet->GetDataType(0, cellType)) != 0) {\n'
     '        detail = "GetDataType rc=" + std::to_string(rc);\n'
     '    } else if (cellType == OHOS::DataShare::DataType::TYPE_NULL) {\n',
     '    } else if ((rc = resultSet->IsColumnNull(0, isNullM)) != 0) {\n'
     '        detail = "IsColumnNull rc=" + std::to_string(rc);\n'
     '    } else if (isNullM) {\n'),
    ('NULL cell reported as PRESENT', '        status = SETTING_PRESENT_NULL;\n', '        status = SETTING_PRESENT;\n'),
    ('NULL cell shape not reported', '        status = SETTING_PRESENT_NULL;\n        detail = describeSettingRows(*resultSet, count);\n',
     '        status = SETTING_PRESENT_NULL;\n'),
    ('JNI emits ABSENT for a stored NULL', '    out[0] = std::to_string(status);',
     '    out[0] = std::to_string(status == OHDataShareClient::SETTING_PRESENT_NULL\n'
     '                            ? OHDataShareClient::SETTING_ABSENT : status);'),
    ('JNI passes a value for a stored NULL', '    has[1] = status == OHDataShareClient::SETTING_PRESENT;',
     '    has[1] = status == OHDataShareClient::SETTING_PRESENT\n'
     '             || status == OHDataShareClient::SETTING_PRESENT_NULL;'),
    ('JNI drops the value of a present row', '    has[1] = status == OHDataShareClient::SETTING_PRESENT;',
     '    has[1] = false;'),
    ('Close skipped on success', '    resultSet->Close();\n    return status;', '    return status;'),
    ('shape not reported', '        status = SETTING_PRESENT;\n        detail = describeSettingRows(*resultSet, count);\n',
     '        status = SETTING_PRESENT;\n'),
    ('shape overwrites the value', '        status = SETTING_PRESENT;\n        detail = describeSettingRows(*resultSet, count);\n',
     '        status = SETTING_PRESENT;\n        detail = describeSettingRows(*resultSet, count);\n        value.clear();\n'),
    ('shape: no row limit', 'const int n = count < 8 ? count : 8;', 'const int n = count;'),
    ('shape: NULL shown as STRING', 'case OHOS::DataShare::DataType::TYPE_NULL: d += "NULL"; break;',
     'case OHOS::DataShare::DataType::TYPE_NULL: d += "STRING"; break;'),
    ('shape: GoToRow rc ignored', '        rc = rs.GoToRow(i);\n        if (rc == 0) rc = rs.GetDataType(0, t);',
     '        rs.GoToRow(i);\n        rc = rs.GetDataType(0, t);'),
    ('shape: described before the value read (cursor left on the last row)',
     '} else if ((rc = resultSet->GetString(0, value)) != 0) {',
     '} else if ((detail = describeSettingRows(*resultSet, count)).empty() || (rc = resultSet->GetString(0, value)) != 0) {'),
    ('shape: GetDataType on column 1', 'if (rc == 0) rc = rs.GetDataType(0, t);', 'if (rc == 0) rc = rs.GetDataType(1, t);'),
    ('shape: column-name rc ignored', '    int rc = rs.GetAllColumnNames(names);\n    if (rc != 0) {',
     '    int rc = rs.GetAllColumnNames(names);\n    if (false) {'),
]


EQUIVALENT = {'GetRowCount rc ignored (equivalent: count starts at -1)'}

# Mutants of the production header, checked by the status agreement with OhSettingRead.
HEADER_MUTS = [
    ('production constant changed to 4', 'static constexpr int SETTING_PRESENT_NULL = 3;',
     'static constexpr int SETTING_PRESENT_NULL = 4;'),
]


BRANCHES = re.compile(r'^native branches: (\d+) failed$', re.M)


def build(work, prelude, func, tag, cxx):
    """('compile', text) when the toolchain does not produce a program; else (exit code, stdout)."""
    src = work / (tag + '.cpp')
    exe = work / tag
    src.write_text(prelude + func + MAIN)
    try:
        c = subprocess.run([cxx, '-std=c++17', '-o', str(exe), str(src)], capture_output=True, text=True)
    except OSError as e:
        return 'compile', str(e)
    if c.returncode != 0 or not exe.exists():
        return 'compile', 'rc=%d %s' % (c.returncode, (c.stdout + c.stderr)[-400:])
    r = subprocess.run([str(exe)], capture_output=True, text=True)
    return r.returncode, r.stdout


def verdict(rc, out):
    """'pass', 'fail' (the scenarios ran and some failed), or 'error' (anything else: a crash, a tool fault)."""
    m = BRANCHES.search(out or '')
    if rc == 0 and m and m.group(1) == '0':
        return 'pass'
    if rc == 1 and m and int(m.group(1)) > 0:
        return 'fail'
    return 'error'


def main():
    cxx = shutil.which('clang++') or shutil.which('g++')
    if not cxx:
        # Mutation evidence needs a compiler: --selftest-mutations fails closed, as --require-cxx does.
        if '--selftest-mutations' in sys.argv:
            print('FAIL: --selftest-mutations needs clang++ or g++ on PATH')
            return 3
        print('SKIP: no clang++/g++ on PATH')
        return 3 if '--require-cxx' in sys.argv else 0
    header, java = HEADER.read_text(), JAVA_READ.read_text()
    fails, decls = statuses(header, java)
    if fails:
        print('\n'.join('FAIL ' + f for f in fails))
        return 1
    prelude = PRELUDE.replace('@@STATUSES@@', decls)
    # Fault injection for the runner itself: every mutant build gets a compiler that does not exist.
    mutant_cxx = '/nonexistent/c++' if '--inject-tool-failure' in sys.argv else cxx
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        rc, out = build(work, prelude, FUNC, 'base', cxx)
        print(out)
        if verdict(rc, out) != 'pass':
            print('BASE FAILED (%s)' % rc)
            return 1
        if '--selftest-mutations' not in sys.argv:
            return 0
        detected = survived = nocompile = errors = 0
        for name, old, new in MUTS:
            if FUNC.count(old) != 1:
                print('MUTATION SETUP ERROR %s (anchor found %d times)' % (name, FUNC.count(old)))
                errors += 1
                continue
            rc, out = build(work, prelude, FUNC.replace(old, new), 'mut', mutant_cxx)
            if rc == 'compile':
                print('MUTATION NOCOMPILE %-50s %s' % (name, out.strip().splitlines()[-1][:90] if out.strip() else ''))
                nocompile += 1
                continue
            v = verdict(rc, out)
            first = next((l for l in (out or '').splitlines() if l.startswith('FAIL')), '')
            if v == 'pass' and name in EQUIVALENT:
                print('mutation equivalent %-48s (expected to survive)' % name)
            elif v == 'pass':
                print('MUTATION SURVIVED %-50s' % name)
                survived += 1
            elif v == 'fail':
                print('mutation detected %-50s %s' % (name, first[:90]))
                detected += 1
            else:
                print('MUTATION ERROR %-50s rc=%s (no scenario verdict)' % (name, rc))
                errors += 1
        # Header mutants: a status changed on one side of JNI only must fail the agreement check.
        for name, old, new in HEADER_MUTS:
            if header.count(old) != 1:
                print('MUTATION SETUP ERROR %s (anchor found %d times)' % (name, header.count(old)))
                errors += 1
                continue
            if statuses(header.replace(old, new), java)[0]:
                print('mutation detected %-50s status agreement check' % name)
                detected += 1
            else:
                print('MUTATION SURVIVED %-50s' % name)
                survived += 1
        total = len(MUTS) + len(HEADER_MUTS) - len(EQUIVALENT)
        print('native mutations: %d/%d detected (+%d equivalent), %d survived, %d nocompile, %d errors'
              % (detected, total, len(EQUIVALENT), survived, nocompile, errors))
        return 0 if detected == total and not (survived or nocompile or errors) else 2


if __name__ == '__main__':
    sys.exit(main())
