"""Commit a group of live preferences without leaving a partial change behind."""
import logging


_FAILED = {
    "en": "Change not saved. Check free space and access to the settings file.",
    "ru": "Изменение не сохранено. Проверьте место на диске и доступ к файлу настроек.",
    "es": "No se guardó el cambio. Comprueba el espacio libre y el acceso al archivo de ajustes.",
    "de": "Änderung nicht gespeichert. Prüfe den freien Speicherplatz und den Zugriff auf die Einstellungsdatei.",
    "fr": "Modification non enregistrée. Vérifiez l’espace libre et l’accès au fichier de paramètres.",
    "zh": "无法保存更改。请检查磁盘空间和设置文件的访问权限。",
    "pt": "A alteração não foi salva. Verifique o espaço livre e o acesso ao arquivo de configurações.",
    "it": "Modifica non salvata. Controlla lo spazio libero e l’accesso al file delle impostazioni.",
    "ar": "تعذّر حفظ التغيير. تحقق من المساحة المتاحة وإمكانية الوصول إلى ملف الإعدادات.",
    "tr": "Değişiklik kaydedilemedi. Boş alanı ve ayarlar dosyasına erişimi kontrol edin.",
    "hi": "बदलाव सहेजा नहीं गया। डिस्क में खाली जगह और सेटिंग फ़ाइल की अनुमति जाँचें।",
    "id": "Perubahan tidak tersimpan. Periksa ruang kosong dan akses ke berkas pengaturan.",
}

_TEMPORARY = {
    "en": "Change applied but not saved. It may be lost after restart.",
    "ru": "Изменение применено, но не сохранено. После перезапуска оно может сброситься.",
    "es": "Cambio aplicado sin guardar. Podría perderse al reiniciar.",
    "de": "Änderung übernommen, aber nicht gespeichert. Sie kann beim Neustart verloren gehen.",
    "fr": "Modification appliquée mais non enregistrée. Elle risque d’être perdue au redémarrage.",
    "zh": "更改已生效，但未保存。重启后可能会恢复原设置。",
    "pt": "Alteração aplicada, mas não salva. Ela pode ser perdida ao reiniciar.",
    "it": "Modifica applicata ma non salvata. Potrebbe andare persa al riavvio.",
    "ar": "طُبّق التغيير دون حفظه. قد تفقده بعد إعادة التشغيل.",
    "tr": "Değişiklik uygulandı ancak kaydedilmedi. Yeniden başlatınca kaybolabilir.",
    "hi": "बदलाव लागू हुआ लेकिन सहेजा नहीं गया। दोबारा शुरू करने पर यह हट सकता है।",
    "id": "Perubahan diterapkan tetapi tidak tersimpan. Perubahan bisa hilang saat aplikasi dimulai ulang.",
}


def save_failure_text(language, *, keep_for_session=False):
    messages = _TEMPORARY if keep_for_session else _FAILED
    return messages.get(language, messages["en"])


def save_profile(owner, *, capture_languages=True):
    """Treat an explicit refusal like a failed write; legacy saves return None."""
    saved = owner.save_config() if capture_languages else owner.save_config(capture_languages=False)
    if saved is False:
        language = getattr(owner, "current_interface_language", "en")
        raise OSError(save_failure_text(language))


def save_preferences(owner, changes, *, keep_for_session=False, capture_languages=True):
    """Revert staged keys on failure, including keys absent in legacy profiles."""
    config = owner.config
    missing = object()
    before = {key: config.get(key, missing) for key in changes}
    config.update(changes)
    try:
        save_profile(owner, capture_languages=capture_languages)
    except (OSError, UnicodeError):
        if not keep_for_session:
            for key, value in before.items():
                if value is missing:
                    config.pop(key, None)
                else:
                    config[key] = value
        raise


def try_save_preferences(owner, changes, *, keep_for_session=False):
    """Use one non-modal notice, even when a stepper produces repeated edits."""
    try:
        save_preferences(owner, changes, keep_for_session=keep_for_session)
    except (OSError, UnicodeError) as error:
        logging.warning("Could not save preferences %s: %s", tuple(changes), error)
        notice = getattr(owner, "_copy_notice", None)
        if notice is not None and not getattr(owner, "force_quit", False):
            language = getattr(owner, "current_interface_language", "en")
            notice.show_message(save_failure_text(language, keep_for_session=keep_for_session),
                                duration_ms=5000, anchor=owner, success=False)
        return False
    return True
