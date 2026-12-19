#include <array>
#include <iostream>
#include <vector>

extern "C" int oh_adapter_install_apk_with_manifest(const char*, int, char*, int);

int main(int argc, char** argv)
{
    // argv is a sequence of staged APK paths in BMS delivery order.
    std::array<char, 65536> buffer;
    for (int i = 1; i < argc; ++i) {
        int rc = oh_adapter_install_apk_with_manifest(argv[i], 100, buffer.data(), buffer.size());
        if (rc > 0) {
            std::vector<char> retry(rc);
            rc = oh_adapter_install_apk_with_manifest(argv[i], 100, retry.data(), retry.size());
            if (rc == 0) {
                std::cout << retry.data() << '\n';
                continue;
            }
        }
        if (rc != 0) {
            std::cerr << "entry rc=" << rc << "\n";
            return 1;
        }
        std::cout << buffer.data() << '\n';
    }
}
