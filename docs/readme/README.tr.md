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
  <a href="README.ar.md">العربية</a> ·
  <strong>Türkçe</strong> ·
  <a href="README.hi.md">हिन्दी</a> ·
  <a href="README.id.md">Bahasa Indonesia</a>
</p>

Oyunları, görselleri ve seçili metni çevirin. Oyun içi bir konuşmayı okumak için ekranın bir bölümünü seçin veya fareyle seçemediğiniz yazıyı kopyalayın.

<a name="download"></a>

## İndir 1.8.3

| Sistem | Kurulum | Taşınabilir |
| --- | --- | --- |
| **Windows** 10/11 · x64 | [EXE](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-windows-x64-installer.exe) | [ZIP](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-windows-portable-x64.zip) |
| **macOS** 13.4+ · Apple Silicon (M1+) | [DMG](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-arm64.dmg) | [ZIP](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-arm64.zip) |
| **macOS** 13.4+ · Intel | [DMG](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-x86_64.dmg) | [ZIP](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-macos-x86_64.zip) |
| **Linux** · x86_64 | [AppImage](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-linux-x86_64.AppImage) | [tar.gz](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/Click-n-Translate-1.8.3-linux-x86_64.tar.gz) |
| **Android** 8.0+ · ARM64 | [APK](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/ClicknTranslate-1.8.3-arm64.apk) | — |

## Bilgisayarda çeviri

Kaynak ve hedef dili seçin. Windows’ta **Ctrl + Alt + T** tuşlarına basıp oyun metninin çevresine bir dikdörtgen çizin. Başka bir uygulamadaki metni seçip **Ctrl + Alt + Q** ile çevirebilirsiniz.

Dinamik çeviri, oyun diyaloğu gibi değişen bir alanı izler. Belgeleri uygulamada açarak özgün metinle çeviriyi yan yana okuyabilirsiniz.

![Bilgisayarda çeviri](../images/translation-demo-v2.gif)

<details>
<summary>Windows’ta güncelleme</summary>

![Windows’ta güncelleme](../images/update-demo.gif)

1.8.2 sürümünden 1.8.3 sürümüne geçiş. İndirme bölümü hızlandırılmıştır.

</details>

## Motorlar ve gizlilik

Google ile çevrimiçi başlayabilirsiniz. Çevrimdışı kullanım için ayarlarda motorlar ve API bölümünden Argos veya Hy-MT ile gerekli modeli kurun. Kendi API anahtarınızı da kullanabilirsiniz. Yerel OCR görüntüyü cihazda işler. Çevrimiçi çeviride metin seçtiğiniz hizmete gönderilir.

### Resim ve belge açma

Ekran görüntüsünü giriş alanına sürükleyin veya Ctrl+V ile yapıştırın. TXT, Markdown, DOCX, metin içeren PDF, HTML ve RTF dosyalarını açabilirsiniz. OCR ayarlarında satırları paragraf olarak birleştirebilirsiniz.

<details>
<summary>Windows kısayolları</summary>

- `Ctrl + Alt + T` — Alanı çevir
- `Ctrl + Alt + C` — Alandaki metni kopyala
- `Ctrl + Alt + F` — Ekranın tamamını çevir
- `Ctrl + Alt + Q` — Seçili metni çevir
- `Ctrl + Shift + Q` — Metni çevirisiyle değiştir
- `Ctrl + Alt + G` — Dinamik çeviriyi başlat veya durdur
- `Ctrl + Shift + Space` — Uygulamayı göster veya gizle

Kısayolları Ayarlar’dan değiştirebilirsiniz. Mac’te Ctrl yerine Command, Alt yerine Option kullanın. Linux’ta kısayolları masaüstü ortamınızda tanımlayın.

</details>

<a name="android"></a>

## Android’de kullanım

1. APK dosyasını Android 8 veya üzeri bir ARM64 telefona kurun. İlk açılışta kaynak ve hedef dili, çeviri hizmetini ve metin tanıma motorunu seçin.
2. Bir oyunda çeviri için ekran çevirisini başlatın. Diğer uygulamaların üzerinde gösterme ve ekran paylaşımı izinlerini verin. Oyuna dönüp yüzen düğmeye dokunun. Bir bölge seçmek için düğmeyi basılı tutun.
3. Yalnızca fotoğraf veya metin çevirmek için galeriden bir görsel açın veya Android’in paylaşım menüsünde Clickn’i seçin. Desteklenen dilleri çevrimdışı kullanmak için ML Kit modellerini önceden indirin.

<p align="center"><img src="../images/android-setup-en-1.8.3.png" alt="Android’de dil ve motor seçimi" width="240"></p>

[Android kılavuzu (EN)](../ANDROID.md) · [Sorun bildir](https://github.com/jabrailkhalil/clickntranslate/issues) · [Lisans GPLv3](../../LICENSE)

Yazılımı ticari amaçlar dahil kullanabilir, değiştirebilir ve dağıtabilirsiniz. Değiştirilmiş sürümleri dağıtırken değişiklikleri belirtin ve geçerli bildirimleri koruyun. İkili dosyaları dağıtırken karşılık gelen kaynak kodu GPLv3 koşullarına uygun olarak sunun.

[Kurulum kılavuzu (EN)](../guides/setup.en.md) · [Gizlilik (EN)](../PRIVACY.md) · [İndirmeyi doğrula (SHA-256)](https://github.com/jabrailkhalil/clickntranslate/releases/download/v1.8.3/SHA256SUMS.txt) · [İmzalar (EN)](../SIGNING_IDENTITIES.md)
