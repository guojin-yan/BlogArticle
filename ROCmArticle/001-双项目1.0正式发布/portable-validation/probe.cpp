#include <hip/hip_runtime_api.h>
#include <iostream>
#include <string>
static std::string escape(const char* s) {
    std::string out;
    for (; *s; ++s) { if (*s == '"' || *s == '\\') out += '\\'; out += *s; }
    return out;
}
int main() {
    int count = 0;
    auto status = hipGetDeviceCount(&count);
    if (status != hipSuccess) { std::cerr << hipGetErrorString(status); return 1; }
    int runtime = 0, driver = 0;
    if (hipRuntimeGetVersion(&runtime) != hipSuccess || hipDriverGetVersion(&driver) != hipSuccess) return 4;
    std::cout << "{\"runtime\":" << runtime << ",\"driver\":" << driver << ",\"devices\":[";
    for (int i = 0; i < count; ++i) {
        hipDeviceProp_t p{};
        if (hipGetDeviceProperties(&p, i) != hipSuccess) return 2;
        if (i) std::cout << ',';
        std::cout << "{\"index\":" << i << ",\"name\":\"" << escape(p.name)
                  << "\",\"architecture\":\"" << escape(p.gcnArchName)
                  << "\",\"totalGlobalMem\":" << p.totalGlobalMem
                  << ",\"multiprocessorCount\":" << p.multiProcessorCount
                  << ",\"pciBus\":" << p.pciBusID << ",\"pciDevice\":" << p.pciDeviceID << '}';
    }
    std::cout << "]}\n";
    return count > 0 ? 0 : 3;
}
