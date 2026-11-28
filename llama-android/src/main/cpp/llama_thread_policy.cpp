#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <string_view>
#include <unistd.h>

// The JNI translation unit is built with these entry points redirected to the functions below.
#undef llama_model_load_from_file
#undef llama_init_from_model
#undef common_sampler_init
#include "ggml-backend.h"
#include "common.h"
#include "sampling.h"
#include "llama.h"
#include "clicktranslate_logging.h"

namespace {
template <typename Number, typename Reader>
Number read_setting(const char *name, Number fallback, Number low, Number high, Reader read) {
    const char *value = std::getenv(name);
    if (!value) return fallback;
    char *tail;
    const auto number = read(value, &tail);
    if (tail != value && *tail == '\0' && std::isfinite(number) && number >= low && number <= high)
        return static_cast<Number>(number);
    LOGw("Ignoring invalid native option %s", name);
    return fallback;
}

int sampler_integer_from_environment(const char *name, int fallback, int low, int high) {
    return read_setting(name, fallback, low, high,
                        [](const char *text, char **end) { return std::strtol(text, end, 10); });
}

float sampler_value_from_environment(const char *name, float fallback, float low, float high) {
    return read_setting(name, fallback, low, high, std::strtof);
}

int core_budget(int available_processors) {
    const int processors = std::max(1, available_processors);
    if (processors == 1) return 1;
    if (processors <= 4) return 2;
    if (processors <= 6) return 4;
    return 6;
}

bool registered_vulkan() {
    const std::string_view tag = "vulkan";
    const size_t count = ggml_backend_reg_count();
    for (size_t i = 0; i < count; ++i) {
        auto backend = ggml_backend_reg_get(i);
        const char *name = backend ? ggml_backend_reg_name(backend) : nullptr;
        if (!name) continue;
        const std::string_view text(name);
        auto found = std::search(text.begin(), text.end(), tag.begin(), tag.end(), [](char a, char b) {
            return (a >= 'A' && a <= 'Z' ? a + ('a' - 'A') : a) == b;
        });
        if (found != text.end()) return true;
    }
    return false;
}

void configure_model_acceleration(llama_model_params &params, bool use_vulkan) {
    static ggml_backend_dev_t no_offload_devices[] = {nullptr};
    params.devices = use_vulkan ? nullptr : no_offload_devices;
    params.n_gpu_layers = use_vulkan ? -1 : 0;
}
}

common_sampler *clicktranslate_common_sampler_init(const llama_model *model, common_params_sampling &params) {
    params.top_k = sampler_integer_from_environment("CLICKTRANSLATE_SAMPLER_TOP_K", params.top_k, 0, 10000);
    params.penalty_repeat = sampler_value_from_environment("CLICKTRANSLATE_SAMPLER_REPEAT_PENALTY", params.penalty_repeat, 0, 4);
    params.penalty_freq = sampler_value_from_environment("CLICKTRANSLATE_SAMPLER_FREQUENCY_PENALTY", params.penalty_freq, 0, 2);
    params.top_p = sampler_value_from_environment("CLICKTRANSLATE_SAMPLER_TOP_P", params.top_p, 0, 1);
    params.temp = sampler_value_from_environment("CLICKTRANSLATE_SAMPLER_TEMPERATURE", params.temp, 0, 2);
    LOGi("sampler temp=%.2f topP=%.2f topK=%d repeat=%.2f freq=%.2f",
         params.temp, params.top_p, params.top_k, params.penalty_repeat, params.penalty_freq);
    return common_sampler_init(model, params);
}

extern "C" llama_model *clicktranslate_llama_model_load_from_file(const char *path, llama_model_params params) {
    const char *option = std::getenv("CLICKTRANSLATE_VULKAN_OFFLOAD");
    const bool use_vulkan = option && std::strcmp(option, "1") == 0 && registered_vulkan();
    configure_model_acceleration(params, use_vulkan);
    LOGi("model load nGpuLayers=%d devices=%s", params.n_gpu_layers, use_vulkan ? "all" : "none");
    auto *result = llama_model_load_from_file(path, params);
    if (result || !use_vulkan) return result;
    LOGw("Vulkan load failed, retrying with CPU");
    configure_model_acceleration(params, false);
    return llama_model_load_from_file(path, params);
}

extern "C" llama_context *clicktranslate_llama_init_from_model(llama_model *model, llama_context_params params) {
    const long online = sysconf(_SC_NPROCESSORS_ONLN);
    const int budget = core_budget(static_cast<int>(std::clamp(online, 1L, 7L)));
    params.n_threads = sampler_integer_from_environment("CLICKTRANSLATE_GENERATION_THREADS", budget, 1, budget);
    params.n_threads_batch = sampler_integer_from_environment("CLICKTRANSLATE_PROMPT_THREADS", budget, 1, budget);
    // Slot zero contains the shared prompt. Each of the eight concurrent items has its own sequence.
    params.n_seq_max = 9;
    params.kv_unified = true;
    LOGi("native thread budget TG=%d PP=%d max=6 sequences=%u", params.n_threads, params.n_threads_batch, params.n_seq_max);
    return llama_init_from_model(model, params);
}
