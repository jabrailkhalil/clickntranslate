"""Startup choices use the same chrome, theme and scale as the running app."""

import logging
from PyQt5 import QtCore
from styled_dialogs import StyledMessageBox


TEXT = {
    'en': ('The app is already running', 'Close the running copy and open this one?',
           'Version {version} will open. Windows belonging to the previous copy will close.',
           'Close and start', 'Open running app', 'Closing the previous copy…', 'Please wait…',
           'Could not close the previous copy. Close it from its tray menu and try again.'),
    'ru': ('Программа уже запущена', 'Закрыть работающую копию и открыть эту?',
           'Будет запущена версия {version}. Окна предыдущей копии закроются.',
           'Закрыть и запустить', 'Открыть работающую', 'Закрываем предыдущую копию…', 'Подождите…',
           'Не удалось закрыть предыдущую копию. Выйдите из неё через меню в трее и повторите запуск.'),
    'de': ('Die App läuft bereits', 'Die laufende Kopie schließen und diese öffnen?',
           'Version {version} wird geöffnet. Die Fenster der bisherigen Kopie werden geschlossen.',
           'Schließen und starten', 'Laufende App öffnen', 'Bisherige Kopie wird geschlossen…', 'Bitte warten…',
           'Die bisherige Kopie konnte nicht beendet werden. Beenden Sie sie über das Tray-Menü und versuchen Sie es erneut.'),
    'fr': ('L’application est déjà ouverte', 'Fermer la copie active et ouvrir celle-ci ?',
           'La version {version} sera ouverte. Les fenêtres de la copie précédente seront fermées.',
           'Fermer et démarrer', 'Ouvrir l’app active', 'Fermeture de la copie précédente…', 'Veuillez patienter…',
           'Impossible de fermer la copie précédente. Quittez-la depuis la zone de notification, puis réessayez.'),
    'es': ('La aplicación ya está abierta', '¿Cerrar la copia activa y abrir esta?',
           'Se abrirá la versión {version}. Se cerrarán las ventanas de la copia anterior.',
           'Cerrar e iniciar', 'Abrir la app activa', 'Cerrando la copia anterior…', 'Espera…',
           'No se pudo cerrar la copia anterior. Ciérrala desde el menú de la bandeja e inténtalo de nuevo.'),
    'zh': ('程序已在运行', '关闭正在运行的副本并打开此副本？',
           '将打开 {version} 版本。之前副本的窗口将关闭。',
           '关闭并启动', '打开运行中的程序', '正在关闭之前的副本…', '请稍候…',
           '无法关闭之前的副本。请从托盘菜单退出后重试。'),

    'pt': ('O aplicativo já está em execução',
     'Fechar a cópia em execução e abrir esta?',
     'A versão {version} será aberta. As janelas da cópia anterior serão fechadas.',
     'Fechar e iniciar',
     'Abra o aplicativo em execução',
     'Fechando a cópia anterior…',
     'Por favor, espere…',
     'Não foi possível fechar a cópia anterior. Feche-o no menu da bandeja e tente novamente.'),
    'it': ("L'app è già in esecuzione",
     'Chiudere la copia in esecuzione e aprire questa?',
     'Si aprirà la versione {version}. Le finestre della copia precedente verranno chiuse.',
     'Chiudi e avvia',
     "Apri l'app in esecuzione",
     'Chiusura della copia precedente...',
     'Per favore aspetta...',
     'Impossibile chiudere la copia precedente. Chiudilo dal menu della barra delle applicazioni e '
     'riprova.'),

    'ar': ('التطبيق قيد التشغيل بالفعل',
     'هل تريد إغلاق النسخة الحالية وفتح هذه النسخة؟',
     'سيُفتح الإصدار {version}. ستُغلق نوافذ النسخة السابقة.',
     'إغلاق وتشغيل',
     'فتح التطبيق الحالي',
     'جارٍ إغلاق النسخة السابقة…',
     'يرجى الانتظار…',
     'تعذر إغلاق النسخة السابقة. أغلقها من قائمة شريط النظام ثم حاول مجددًا.'),

    'tr': ('Uygulama zaten çalışıyor',
     'Çalışan kopya kapatılıp bu açılsın mı?',
     '{version} sürümü açılacak. Önceki kopyanın pencereleri kapanacak.',
     'Kapat ve başlat',
     'Çalışan uygulamayı aç',
     'Önceki kopya kapatılıyor…',
     'Lütfen bekleyin…',
     'Önceki kopya kapatılamadı. Tepsi menüsünden kapatıp tekrar deneyin.'),
    'hi': ('ऐप पहले से चल रहा है',
     'चल रही प्रति बंद करके यह खोलें?',
     'संस्करण {version} खुलेगा। पिछली प्रति की विंडो बंद होंगी।',
     'बंद करके शुरू करें',
     'चल रहा ऐप खोलें',
     'पिछली प्रति बंद हो रही है…',
     'प्रतीक्षा करें…',
     'पिछली प्रति बंद नहीं हुई। ट्रे मेनू से बंद करके फिर कोशिश करें।'),
    'id': ('Aplikasi sudah berjalan',
     'Tutup salinan berjalan dan buka yang ini?',
     'Versi {version} akan dibuka. Jendela salinan sebelumnya akan ditutup.',
     'Tutup dan mulai',
     'Buka aplikasi berjalan',
     'Menutup salinan sebelumnya…',
     'Harap tunggu…',
     'Tidak dapat menutup salinan sebelumnya. Tutup dari menu baki sistem lalu coba lagi.'),
}


def replacement_dialog(language, version):
    labels = TEXT.get(language, TEXT['en'])
    box = StyledMessageBox()
    box.setInterfaceLanguage(language)
    box.setWindowTitle(labels[0])
    box.setText(labels[1])
    box.setInformativeText(labels[2].format(version=version))
    box.setIcon(StyledMessageBox.Question)
    box.replace_button = box.addButton(labels[3], StyledMessageBox.AcceptRole)
    box.replace_button.setObjectName('primaryButton')
    box.existing_button = box.addButton(labels[4], StyledMessageBox.RejectRole)
    box.setDefaultButton(box.existing_button)
    box.setEscapeButton(box.existing_button)
    return box


def ask_replacement(language, version):
    box = replacement_dialog(language, version)
    box.exec_()
    replace = box.clickedButton() is box.replace_button
    box.deleteLater()
    return replace


class _CloseWorker(QtCore.QThread):
    def __init__(self, close):
        super().__init__()
        self.close = close
        self.succeeded = False

    def run(self):
        try:
            self.succeeded = bool(self.close())
        except Exception:
            logging.exception('Could not replace the running app')


class _ClosingDialog(StyledMessageBox):
    def reject(self):
        # Shutdown has already been requested. Keep this short wait visible;
        # closing it must not leave a running worker without its Qt owner.
        pass


def close_with_progress(language, close):
    labels = TEXT.get(language, TEXT['en'])
    box = _ClosingDialog()
    box.setInterfaceLanguage(language)
    box.setWindowTitle(labels[0])
    box.setText(labels[5])
    box.setIcon(StyledMessageBox.Information)
    box.addButton(labels[6], StyledMessageBox.ActionRole).setEnabled(False)
    box.title_bar.close_button.setEnabled(False)
    worker = _CloseWorker(close)
    worker.finished.connect(box.accept)
    worker.start()
    box.exec_()
    worker.wait()
    succeeded = worker.succeeded
    box.deleteLater()
    worker.deleteLater()
    return succeeded


def show_replacement_error(language):
    labels = TEXT.get(language, TEXT['en'])
    box = StyledMessageBox()
    box.setInterfaceLanguage(language)
    box.setWindowTitle(labels[0])
    box.setText(labels[7])
    box.setIcon(StyledMessageBox.Warning)
    box.setStandardButtons(StyledMessageBox.Ok)
    box.exec_()


SETTINGS_READ_ERROR = {
    'en': 'Could not read the settings file. It was not changed. Restore access to the file, then open the app again.',
    'ru': 'Не удалось прочитать файл настроек. Он не изменён. Восстановите доступ к файлу и запустите приложение снова.',
    'de': 'Die Einstellungsdatei konnte nicht gelesen werden. Sie wurde nicht geändert. Stellen Sie den Zugriff wieder her und starten Sie die App neu.',
    'es': 'No se pudo leer el archivo de ajustes. No se ha modificado. Restaura el acceso al archivo y vuelve a abrir la aplicación.',
    'fr': 'Impossible de lire le fichier de réglages. Il n’a pas été modifié. Rétablissez l’accès au fichier, puis relancez l’application.',
    'zh': '无法读取设置文件。文件未被修改。请恢复对该文件的访问权限，然后重新打开应用。',
    'pt': 'Não foi possível ler o arquivo de configurações. Ele não foi alterado. Restabeleça o acesso ao arquivo e abra o aplicativo novamente.',
    'it': 'Impossibile leggere il file delle impostazioni. Il file non è stato modificato. Ripristina l’accesso e riapri l’app.',
    'ar': 'تعذّرت قراءة ملف الإعدادات. لم يُعدّل الملف. استعد إمكانية الوصول إليه، ثم افتح التطبيق من جديد.',
    'tr': 'Ayar dosyası okunamadı. Dosya değiştirilmedi. Dosya erişimini yeniden sağlayın ve uygulamayı tekrar açın.',
    'hi': 'सेटिंग्स फ़ाइल पढ़ी नहीं जा सकी। इसमें कोई बदलाव नहीं किया गया। फ़ाइल की पहुँच बहाल करें और ऐप फिर से खोलें।',
    'id': 'Berkas pengaturan tidak dapat dibaca. Berkas tidak diubah. Pulihkan akses ke berkas, lalu buka kembali aplikasi.',
}


def show_settings_read_error(language):
    box = StyledMessageBox()
    box.setInterfaceLanguage(language)
    box.setWindowTitle("Click'n'Translate")
    box.setText(SETTINGS_READ_ERROR.get(language, SETTINGS_READ_ERROR['en']))
    box.setIcon(StyledMessageBox.Warning)
    box.setStandardButtons(StyledMessageBox.Ok)
    box.exec_()
    box.deleteLater()
