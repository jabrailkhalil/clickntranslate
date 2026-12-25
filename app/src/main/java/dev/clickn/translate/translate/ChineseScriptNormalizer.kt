package dev.clickn.translate.translate

import java.util.Locale

internal object ChineseScriptNormalizer {
    enum class TargetScript { SIMPLIFIED, TRADITIONAL }

    fun targetScriptFor(targetLang: String): TargetScript? {
        val tag = targetLang.trim().replace('_', '-').lowercase(Locale.ROOT)
        if (tag == "zh") return TargetScript.SIMPLIFIED
        if (!tag.startsWith("zh-")) return null
        val suffix = tag.substring(3)
        return when (suffix.substringBefore('-')) {
            "hant", "cht" -> TargetScript.TRADITIONAL
            "hans", "chs" -> TargetScript.SIMPLIFIED
            else -> when (suffix) {
                "cn", "sg", "my" -> TargetScript.SIMPLIFIED
                "tw", "hk", "mo" -> TargetScript.TRADITIONAL
                else -> null
            }
        }
    }

    fun normalizeForTarget(text: String, targetLang: String): String {
        if (text.isEmpty()) return text
        return when (targetScriptFor(targetLang)) {
            TargetScript.SIMPLIFIED -> simplified.convert(text)
            TargetScript.TRADITIONAL -> traditional.convert(text)
            null -> text
        }
    }

    private val simplified by lazy { Conversion("Traditional-Simplified", reverse = false) }
    private val traditional by lazy { Conversion("Simplified-Traditional", reverse = true) }

    // The system transliterator is available from API 29. On older releases retain the UI vocabulary locally.
    private class Conversion(id: String, reverse: Boolean) {
        private val system = runCatching {
            val type = Class.forName("android.icu.text.Transliterator")
            val converter = checkNotNull(type.getMethod("getInstance", String::class.java).invoke(null, id))
            val method = type.getMethod("transliterate", String::class.java)
            val convert: (String) -> String = { value -> synchronized(converter) { method.invoke(converter, value) as String } }
            convert
        }.getOrNull()
        private val words: Map<Char, List<Pair<String, String>>> by lazy {
            val alternatives = vocabulary.trimIndent().split(Regex("\\s+"))
            val entries = alternatives.map { pair ->
                val from = pair.substringBefore('=')
                val to = pair.substringAfter('=')
                if (reverse) to to from else from to to
            }
            entries.distinctBy { it.first }.sortedByDescending { it.first.length }.groupBy { it.first.first() }
        }
        private val characters: Map<Char, Char> by lazy {
            buildMap {
                for (pair in characterPairs.trimIndent().split(Regex("\\s+"))) {
                    if (reverse) putIfAbsent(pair[1], pair[0]) else put(pair[0], pair[1])
                }
                // 制 can also mean "regulate"; the single character is ambiguous.
                if (reverse) remove('制')
            }
        }

        fun convert(input: String): String = buildString(input.length) {
            var start = 0
            var index = 0
            while (index < input.length) {
                val term = words[input[index]]?.firstOrNull { input.startsWith(it.first, index) }
                if (term == null) {
                    index++
                    continue
                }
                appendConvertedRange(input, start, index)
                append(term.second)
                index += term.first.length
                start = index
            }
            appendConvertedRange(input, start, input.length)
        }

        private fun StringBuilder.appendConvertedRange(input: String, start: Int, end: Int) {
            if (start == end) return
            // ICU needs surrounding characters to distinguish names and ambiguous words.
            // Keep each stretch between regional vocabulary entries intact.
            val native = system
            if (native != null) {
                append(native(input.substring(start, end)))
            } else {
                for (i in start until end) append(characters[input[i]] ?: input[i])
            }
        }
    }

    private const val vocabulary = """
        後臺=后台 後台=后台 臺灣=台湾 台灣=台湾 軟體=软件 伺服器=服务器 裏面=里面 裡面=里面 資料=数据 資訊=资讯 網路=网络 網絡=网络
        螢幕=屏幕 滑鼠=鼠标 檔案=文件 預設=默认 儲存=保存 設定=设置 畫面=画面 圖像=图像 圖片=图片 載入=加载
        傳送=发送 執行=执行 語言=语言 翻譯=翻译 簡體=简体 繁體=繁体 啟動=启动 關閉=关闭 開啟=开启 應用程式=应用程序
        應用=应用 視窗=窗口 視訊=视频 音訊=音频 佇列=队列 記憶體=内存 內容=内容 使用者=用户 帳號=账号 密碼=密码
        登入=登录 登出=退出 匯入=导入 匯出=导出 品質=质量 訊息=消息 壓縮=压缩 瀏覽=浏览 搜尋=搜索 選擇=选择
        顯示=显示 隱藏=隐藏 複製=复制 貼上=粘贴 刪除=删除 備份=备份 還原=还原 錯誤=错误 偵測=检测 識別=识别
    """
    private const val characterPairs = """
        這这 個个 還还 沒没 與与 為为 請请 結结 轉转 後后 裏里 裡里 臺台 灣湾 體体 簡简 軟软 資资 訊讯 網网
        絡络 語语 譯译 畫画 圖图 啟启 動动 關关 開开 應应 視视 頻频 儲储 檔档 預预 設设 執执 載载 傳传 發发
        選选 擇择 顯显 隱隐 複复 製制 貼贴 刪删 錯错 誤误 偵侦 測测 識识 別别 內内 帳帐 號号 碼码 錄录
        匯汇 導导 壓压 縮缩 瀏浏 覽览 尋寻 質质 準准 確确 電电 機机 務务 線线 連连 離离 獲获 異异 狀状 態态
        當当 長长 時时 間间 標标 題题 頁页 項项 類类 節节 點点 數数 據据 萬万 億亿
    """
}
