#include "ggml.h"
#include "clicktranslate_logging.h"

// The object-file check looks for this unresolved symbol with diagnostics enabled.
// A different argument at every level also makes individual call sites visible in the disassembly.
extern const char *expensive_log_argument();

extern "C" void clicktranslate_logging_smoke(ggml_log_level level) {
    aichat_android_log_callback(level, "callback test", nullptr);
    LOGe("error: %s", expensive_log_argument());
    LOGw("warning: %s", expensive_log_argument());
    LOGi("info: %s", expensive_log_argument());
    LOGd("debug: %s", expensive_log_argument());
    LOGv("verbose: %s", expensive_log_argument());
}
