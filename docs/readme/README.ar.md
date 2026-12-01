<p align="center"><img src="../../src/icons/icon.png" alt="" width="72" height="72"></p>

<h1 align="center">Click’n’Translate</h1>

<a name="readme-languages"></a>

<p align="center">
  <a href="../../README.md">English</a> ·
  <a href="README.ru.md">Русский</a> ·
  <a href="README.es.md">Español</a> ·
  <a href="README.de.md">Deutsch</a> ·
  <a href="README.fr.md">Français</a> ·
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="README.pt.md">Português</a> ·
  <a href="README.it.md">Italiano</a> ·
  <strong>العربية</strong> ·
  <a href="README.tr.md">Türkçe</a> ·
  <a href="README.hi.md">हिन्दी</a> ·
  <a href="README.id.md">Bahasa Indonesia</a>
</p>

مترجم الشاشة للألعاب والصور والنص المحدد. حدّد جزءًا من الشاشة لقراءة الترجمة، أو انسخ النص الذي يتعذّر تحديده بالماوس.

<a name="download"></a>

## تنزيل 1.8.3

| النظام | التثبيت | النسخة المحمولة |
| --- | --- | --- |
| **Windows** 10/11 · x64 | [EXE](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-windows-x64-installer.exe) | [ZIP](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-windows-portable-x64.zip) |
| **macOS** 13.4+ · Apple Silicon (M1+) | [DMG](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-arm64.dmg) | [ZIP](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-arm64.zip) |
| **macOS** 13.4+ · Intel | [DMG](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-x86_64.dmg) | [ZIP](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-x86_64.zip) |
| **Linux** · x86_64 | [AppImage](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-linux-x86_64.AppImage) | [tar.gz](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-linux-x86_64.tar.gz) |
| **Android** 8.0+ · ARM64 | [APK](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/ClicknTranslate-1.8.3-arm64.apk) | — |

## الترجمة على الكمبيوتر

افتح التطبيق واختر لغة النص ولغة الترجمة. في Windows اضغط على **Ctrl + Alt + T** وارسم مستطيلاً حول الحوار في اللعبة. للترجمة من تطبيق آخر حدّد النص ثم اضغط على **Ctrl + Alt + Q**.

يتابع وضع الترجمة الديناميكية منطقة تتغير باستمرار مثل حوار اللعبة. لقراءة مستند افتحه في التطبيق واعرض الأصل والترجمة جنبًا إلى جنب.

![الترجمة على الكمبيوتر](../images/translation-demo-v2.gif)

<details>
<summary>التحديث على Windows</summary>

![التحديث على Windows](../images/update-demo.gif)

تحديث من 1.8.2 إلى 1.8.3. سُرّع مقطع التنزيل في التسجيل.

</details>

## المحركات والخصوصية

يمكنك البدء بخدمة Google عبر الإنترنت. للترجمة محليًا، افتح إعدادات المحركات وواجهة API وثبّت Argos أو Hy-MT والنموذج المناسب. يمكنك أيضًا ربط خدمة بمفتاح API خاص بك. يعالج OCR المحلي الصورة على جهازك. يرسل المترجم عبر الإنترنت النص إلى الخدمة المختارة.

### فتح الصور والمستندات

اسحب لقطة شاشة إلى خانة الإدخال أو الصقها باستخدام Ctrl+V. يمكنك فتح ملفات TXT وMarkdown وDOCX وPDF النصية وHTML وRTF. لعرض نص متصل، فعّل دمج أسطر OCR في فقرات.

<details>
<summary>اختصارات Windows</summary>

- `Ctrl + Alt + T` — ترجمة منطقة
- `Ctrl + Alt + C` — نسخ النص من منطقة
- `Ctrl + Alt + F` — ترجمة الشاشة كاملة
- `Ctrl + Alt + Q` — ترجمة النص المحدد
- `Ctrl + Shift + Q` — استبدال النص بترجمته
- `Ctrl + Alt + G` — بدء الترجمة الديناميكية أو إيقافها
- `Ctrl + Shift + Space` — إظهار التطبيق أو إخفاؤه

يمكن تغيير الاختصارات من الإعدادات. على Mac استخدم Command بدل Ctrl وOption بدل Alt. على Linux اضبط الاختصارات في بيئة سطح المكتب.

</details>

<a name="android"></a>

## استخدام Android

1. ثبّت ملف APK على هاتف ARM64 يعمل بنظام Android 8 أو أحدث. اختر لغتي المصدر والهدف، ثم خدمة الترجمة ومحرك التعرف على النص.
2. للترجمة داخل لعبة، ابدأ ترجمة الشاشة واسمح بالعرض فوق التطبيقات ووافق على مشاركة الشاشة. افتح اللعبة واضغط على الزر العائم لعرض الترجمة. اضغط مطولًا لاختيار منطقة.
3. لترجمة صورة أو نص فقط، افتح الصورة من المعرض أو شارك النص مع Clickn. يمكنك تنزيل نموذج PaddleOCR العربي للتعرف على النص العربي محليًا.

<p align="center"><img src="../images/android-setup-en-1.8.3.png" alt="اختيار اللغات ومحركات الترجمة على Android" width="240"></p>

[دليل Android (EN)](../ANDROID.md) · [الإبلاغ عن مشكلة](https://github.com/jabrailkhalil/clickntranslate/issues) · [الترخيص GPLv3](../../LICENSE)

يجوز استخدام البرنامج وتعديله وتوزيعه، حتى لأغراض تجارية. عند توزيع نسخة معدّلة، بيّن التغييرات واحتفظ بالإشعارات المنطبقة. وعند توزيع الملفات التنفيذية، أتِح الشفرة المصدرية المقابلة وفقًا لشروط GPLv3.

[دليل التثبيت (EN)](../guides/setup.en.md) · [الخصوصية (EN)](../PRIVACY.md) · [تحقق من التنزيل (SHA-256)](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/SHA256SUMS.txt) · [التوقيعات (EN)](../SIGNING_IDENTITIES.md)
