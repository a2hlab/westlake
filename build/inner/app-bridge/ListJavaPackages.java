import com.sun.source.tree.ClassTree;
import com.sun.source.tree.CompilationUnitTree;
import com.sun.source.tree.ExpressionTree;
import com.sun.source.tree.IdentifierTree;
import com.sun.source.tree.MemberSelectTree;
import com.sun.source.util.JavacTask;
import com.sun.source.util.Trees;
import java.io.BufferedReader;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.util.List;
import java.util.HashMap;
import javax.tools.Diagnostic;
import javax.tools.DiagnosticCollector;
import javax.tools.JavaFileObject;
import javax.tools.ToolProvider;

/** Lists the declared package and path for each source, using javac's parser. */
class ListJavaPackages {
    private static String packageName(ExpressionTree tree) {
        if (tree == null) return "";
        if (tree instanceof IdentifierTree identifier) return identifier.getName().toString();
        if (tree instanceof MemberSelectTree select) {
            return packageName(select.getExpression()) + "." + select.getIdentifier();
        }
        return tree.toString();
    }

    public static void main(String[] args) throws Exception {
        var reader = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
        // UTF-8 out whatever the locale: under LANG=C two non-ASCII package names both printed as "?" (C798)
        var out = new PrintStream(new FileOutputStream(FileDescriptor.out), true, StandardCharsets.UTF_8);
        var paths = reader.lines().filter(line -> !line.isEmpty()).map(Path::of).toList();
        if (paths.isEmpty()) {
            return;
        }
        var compiler = ToolProvider.getSystemJavaCompiler();
        var diagnostics = new DiagnosticCollector<JavaFileObject>();
        try (var files = compiler.getStandardFileManager(diagnostics, null, StandardCharsets.UTF_8)) {
            var sources = new java.util.ArrayList<JavaFileObject>();
            for (var source : files.getJavaFileObjectsFromPaths(paths)) {
                source.getCharContent(false); // Report unreadable sources before staging changes.
                sources.add(source);
            }
            var task = (JavacTask) compiler.getTask(null, files, diagnostics,
                    List.of("--release", "21", "-proc:none", "-Xmaxerrs", "2147483647"), null,
                    sources);
            var units = new java.util.ArrayList<CompilationUnitTree>();
            var excluded = new HashMap<java.net.URI, Long>();
            var positions = Trees.instance(task).getSourcePositions();
            for (CompilationUnitTree unit : task.parse()) {
                units.add(unit);
                var pkg = packageName(unit.getPackageName());
                if (!pkg.isEmpty() && !pkg.equals("adapter") && !pkg.startsWith("adapter.")) {
                    long packageEnd = positions.getEndPosition(unit, unit.getPackage());
                    if (packageEnd != Diagnostic.NOPOS) {
                        excluded.put(unit.getSourceFile().toUri(), packageEnd);
                    }
                }
            }
            var errors = diagnostics.getDiagnostics().stream()
                    .filter(d -> d.getKind() == Diagnostic.Kind.ERROR)
                    .filter(d -> d.getSource() == null ||
                            d.getPosition() <= excluded.getOrDefault(d.getSource().toUri(), Long.MAX_VALUE))
                    .toList();
            if (!errors.isEmpty()) {
                errors.forEach(System.err::println);
                System.exit(1);
            }
            if (units.size() != paths.size()) {
                throw new IllegalStateException("Javac did not return a package result for every file");
            }
            // A name outside the BMP is refused: this scan prints standard UTF-8 (4 bytes) while dexdump prints DEX's
            // modified UTF-8 (a 6-byte surrogate pair), so the roster check could never match it (#222 review r4).
            for (CompilationUnitTree unit : units) {
                var names = new java.util.ArrayList<String>(List.of(packageName(unit.getPackageName())));
                for (var declaration : unit.getTypeDecls()) {
                    if (declaration instanceof ClassTree type) names.add(type.getSimpleName().toString());
                }
                for (var name : names) {
                    if (name.codePoints().anyMatch(Character::isSupplementaryCodePoint)) {
                        System.err.println("[ERROR] " + Path.of(unit.getSourceFile().toUri()) + ": name '" + name
                                + "' has a character outside the BMP; package and class names must stay within U+FFFF");
                        System.exit(1);
                    }
                }
            }
            boolean listClasses = args.length > 0 && args[0].equals("--classes");
            var excludedFiles = List.of(args);
            for (CompilationUnitTree unit : units) {
                if (listClasses) {
                    var path = Path.of(unit.getSourceFile().toUri());
                    var packageName = packageName(unit.getPackageName());
                    if (packageName.startsWith("adapter.") && !excludedFiles.contains(path.getFileName().toString())) {
                        for (var declaration : unit.getTypeDecls()) {
                            if (declaration instanceof ClassTree type && type.getSimpleName().length() > 0) {
                                out.println("L" + packageName.replace('.', '/') + "/" + type.getSimpleName() + ";");
                            }
                        }
                    }
                    continue;
                }
                var pkg = packageName(unit.getPackageName());
                out.println(pkg + "\t" + Path.of(unit.getSourceFile().toUri()));
            }
            out.flush();
            if (out.checkError()) {
                throw new java.io.IOException("Could not write the Java package scan");
            }
        }
    }
}
