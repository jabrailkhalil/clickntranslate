from theme_presets import SOFT_WHITE, chrome_tokens, is_dark_theme
import sys
import asyncio
import os
import json
import logging
import logging.handlers
import subprocess
import tempfile
from datetime import datetime
from dataclasses import dataclass
import shutil
import time
import re
import functools
import threading
import math
import stat
import weakref
from itertools import chain, count
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy

from ui_scaling import ScaledIconToolButton
from button_styles import button_qss
from settings_window import LanguageSwapButton
from capture_widgets import CaptureLanguageCombo as DropDownCombo
from assistant_motion import notify_current_activity
from window_appearance import style_capture_controls
from ocr_text_layout import (ocr_box_bounds, ocr_text_from_items, positioned_line_text,
                             windows_ocr_lines, windows_word_rects,
                             parse_ocr_rows as _parse_easyocr_output,
                             parse_rapidocr_output as _parse_rapidocr_output)

from PyQt5 import QtWidgets, QtCore, QtGui, sip
from PyQt5.QtWidgets import QApplication, QWidget, QMessageBox
from styled_dialogs import NativeDialogFrameFilter, StyledMessageBox, install_qt_exception_guard

QMessageBox = StyledMessageBox
from languages import (
    LANGUAGES as APP_LANGUAGES,
    available_translation_pair,
    default_target_for_source,
    detect_language_code,
    easyocr_language_codes,
    language_likelihood_score,
    language_display_name,
    language_icon_path,
    language_short_label,
    ocr_translate_options,
    tesseract_language_code,
    windows_ocr_tag,
)
import platform_support
import portable_paths

APP_LANGUAGE_CODES = {language.code for language in APP_LANGUAGES}

OCR_UI_TEXT = {
    "en": {
        "tess_download_data": "Tesseract: downloading {language} language data...", "tess_downloading": "Tesseract: downloading {language}... {percent}%",
        "tess_ready": "Tesseract: {language} language data is ready", "tess_retrying": "Tesseract: retrying {language} download ({attempt}/{total})...", "recognizing": "Recognizing text...",
        "win_missing_title": "Windows OCR pack missing", "win_unavailable": "Windows OCR is not available right now.",
        "win_components": "Windows OCR components failed to load. The app can continue with Tesseract if it is installed.",
        "win_unsupported": "Windows OCR does not support: {language} ({tag}).",
        "win_pack": "The Windows OCR language pack is probably not installed. You can open Windows language settings and add the required language.",
        "win_continue": "Recognition will continue with Tesseract now.", "win_stopped": "Tesseract was not found, so recognition for this language is stopped.",
        "open_windows": "Open Windows settings", "continue_tesseract": "Continue with Tesseract", "close": "Close",
        "recognition_failed": "Recognition failed", "engine_unavailable": "{engine} is unavailable",
        "engine_unavailable_info": "The {engine} engine is not installed or failed to load.\n\nTry:\n• Choose {engine} in settings and install the local package\n• Choose another OCR engine in settings",
        "engine_unreliable": "{engine} did not find reliable text",
        "engine_unreliable_info": "{engine} did not detect text with enough confidence.\n\nTry:\n• Check the selected recognition language\n• Select a tighter, higher-contrast area\n• Switch to another OCR engine",
        "auto_unreliable": "Text was not recognized reliably",
        "auto_unreliable_info": "Weak results were filtered out so noise is not sent to the translator.\n\nTry:\n• Select the text area more tightly, without extra borders or background\n• Choose the specific source language\n• Try another OCR engine or install the Windows OCR language pack",
        "not_recognized": "😔 Text not recognized", "not_recognized_info": "Try:\n• Select an area with larger text\n• Make sure the text has good contrast\n• Choose a different OCR engine in settings",
        "translate": "Translate", "ocr_init_failed": "OCR initialization failed", "screen_no_text": "No text recognized on screen",
        "translation_failed": "Translation failed", "translating_screen": "Translating screen...", "fullscreen_hint": "Esc / Right-click — close",
        "no_installed_languages": "No OCR languages installed",
        "no_installed_translation_pairs": "No installed translation pairs",
        "tess_language_missing": "Tesseract: the {language} language pack is not installed.",
        "install_languages_first": "Install a language first in Settings → Language packages.",
        "language_packages": "Language packages",
        "swap_languages": "Swap languages",
        "source_language": "Recognition language",
        "target_language": "Translation language",
    },
    "ru": {
        "tess_download_data": "Tesseract: скачиваю языковой пакет {language}...", "tess_downloading": "Tesseract: скачиваю {language}... {percent}%",
        "tess_ready": "Tesseract: пакет {language} готов", "tess_retrying": "Tesseract: повторная загрузка {language} ({attempt}/{total})...", "recognizing": "Распознаю текст...",
        "win_missing_title": "Пакет Windows OCR не найден", "win_unavailable": "Windows OCR сейчас недоступен.",
        "win_components": "Компоненты Windows OCR не загрузились. Можно продолжить через Tesseract, если он установлен.",
        "win_unsupported": "Windows OCR не поддерживает язык: {language} ({tag}).",
        "win_pack": "Скорее всего, в Windows не установлен языковой пакет распознавания. Можно открыть настройки языка Windows и установить нужный язык.",
        "win_continue": "Сейчас распознавание продолжится через Tesseract.", "win_stopped": "Tesseract не найден, поэтому распознавание для этого языка остановлено.",
        "open_windows": "Открыть настройки Windows", "continue_tesseract": "Продолжить через Tesseract", "close": "Закрыть",
        "recognition_failed": "Не удалось распознать", "engine_unavailable": "{engine} недоступен",
        "engine_unavailable_info": "Движок {engine} не установлен или не загрузился.\n\nПопробуйте:\n• Выбрать {engine} в настройках и установить локальный пакет\n• Выбрать другой OCR-движок в настройках",
        "engine_unreliable": "{engine} не нашёл надёжный текст",
        "engine_unreliable_info": "{engine} не обнаружил текст с достаточной уверенностью.\n\nПопробуйте:\n• Проверить выбранный язык распознавания\n• Выделить область точнее и контрастнее\n• Переключиться на другой OCR-движок",
        "auto_unreliable": "Текст не распознан надёжно",
        "auto_unreliable_info": "Слабые результаты отфильтрованы, чтобы не отправлять мусор в переводчик.\n\nПопробуйте:\n• Выделить область точнее, без лишних рамок и фона\n• Выбрать конкретный язык текста\n• Попробовать другой OCR-движок или установить языковой пакет Windows OCR",
        "not_recognized": "😔 Текст не распознан", "not_recognized_info": "Попробуйте:\n• Выделить область с более крупным текстом\n• Убедиться, что текст контрастный\n• Выбрать другой OCR-движок в настройках",
        "translate": "Перевести", "ocr_init_failed": "Не удалось запустить OCR", "screen_no_text": "Текст на экране не распознан",
        "translation_failed": "Ошибка перевода", "translating_screen": "Перевод экрана...", "fullscreen_hint": "Esc / ПКМ — закрыть",
        "no_installed_languages": "Нет установленных языков OCR",
        "no_installed_translation_pairs": "Нет установленных направлений перевода",
        "tess_language_missing": "Не установлен языковой пакет Tesseract: {language}.",
        "install_languages_first": "Сначала установите язык: Настройки → Языковые пакеты.",
        "language_packages": "Языковые пакеты",
        "swap_languages": "Поменять языки местами",
        "source_language": "Язык распознавания",
        "target_language": "Язык перевода",
    },
    "es": {
        "tess_download_data": "Tesseract: descargando datos de idioma para {language}...", "tess_downloading": "Tesseract: descargando {language}... {percent}%",
        "tess_ready": "Tesseract: los datos de {language} están listos", "tess_retrying": "Tesseract: reintentando la descarga de {language} ({attempt}/{total})...", "recognizing": "Reconociendo texto...",
        "win_missing_title": "Falta el paquete de Windows OCR", "win_unavailable": "Windows OCR no está disponible ahora.",
        "win_components": "No se pudieron cargar los componentes de Windows OCR. La aplicación puede continuar con Tesseract si está instalado.",
        "win_unsupported": "Windows OCR no admite: {language} ({tag}).", "win_pack": "Probablemente no está instalado el paquete de idioma de Windows OCR. Puedes abrir la configuración de idioma de Windows y añadir el idioma necesario.",
        "win_continue": "El reconocimiento continuará ahora con Tesseract.", "win_stopped": "No se encontró Tesseract, por lo que se detuvo el reconocimiento para este idioma.",
        "open_windows": "Abrir configuración de Windows", "continue_tesseract": "Continuar con Tesseract", "close": "Cerrar",
        "recognition_failed": "Error de reconocimiento", "engine_unavailable": "{engine} no está disponible",
        "engine_unavailable_info": "El motor {engine} no está instalado o no se pudo cargar.\n\nPrueba:\n• Elige {engine} en la configuración e instala el paquete local\n• Elige otro motor OCR",
        "engine_unreliable": "{engine} no encontró texto fiable", "engine_unreliable_info": "{engine} no detectó texto con suficiente confianza.\n\nPrueba:\n• Revisa el idioma de reconocimiento\n• Selecciona un área más ajustada y con más contraste\n• Cambia de motor OCR",
        "auto_unreliable": "El texto no se reconoció de forma fiable", "auto_unreliable_info": "Los resultados débiles se filtraron para no enviar ruido al traductor.\n\nPrueba:\n• Selecciona el área con más precisión\n• Elige el idioma de origen\n• Usa otro motor OCR o instala el paquete de Windows OCR",
        "not_recognized": "😔 No se reconoció el texto", "not_recognized_info": "Prueba:\n• Selecciona texto más grande\n• Comprueba que tenga buen contraste\n• Elige otro motor OCR",
        "translate": "Traducir", "ocr_init_failed": "No se pudo iniciar OCR", "screen_no_text": "No se reconoció texto en la pantalla",
        "translation_failed": "Error de traducción", "translating_screen": "Traduciendo la pantalla...", "fullscreen_hint": "Esc / Botón derecho — cerrar",
        "no_installed_languages": "No hay idiomas OCR instalados",
        "no_installed_translation_pairs": "No hay direcciones de traducción instaladas",
        "tess_language_missing": "Tesseract: no está instalado el paquete de idioma para {language}.",
        "install_languages_first": "Instala primero un idioma en Ajustes → Paquetes de idioma.",
        "language_packages": "Paquetes de idioma",
        "swap_languages": "Intercambiar idiomas",
        "source_language": "Idioma de reconocimiento",
        "target_language": "Idioma de traducción",
    },
    "de": {
        "tess_download_data": "Tesseract: Sprachdaten für {language} werden heruntergeladen...", "tess_downloading": "Tesseract: {language} wird heruntergeladen... {percent}%",
        "tess_ready": "Tesseract: Sprachdaten für {language} sind bereit", "tess_retrying": "Tesseract: {language} wird erneut geladen ({attempt}/{total})...", "recognizing": "Text wird erkannt...",
        "win_missing_title": "Windows-OCR-Paket fehlt", "win_unavailable": "Windows OCR ist momentan nicht verfügbar.",
        "win_components": "Windows-OCR-Komponenten konnten nicht geladen werden. Die App kann mit Tesseract fortfahren, wenn es installiert ist.",
        "win_unsupported": "Windows OCR unterstützt {language} ({tag}) nicht.", "win_pack": "Das Windows-OCR-Sprachpaket ist wahrscheinlich nicht installiert. Öffne die Windows-Spracheinstellungen und füge die benötigte Sprache hinzu.",
        "win_continue": "Die Erkennung wird jetzt mit Tesseract fortgesetzt.", "win_stopped": "Tesseract wurde nicht gefunden; die Erkennung für diese Sprache wurde gestoppt.",
        "open_windows": "Windows-Einstellungen öffnen", "continue_tesseract": "Mit Tesseract fortfahren", "close": "Schließen",
        "recognition_failed": "Erkennung fehlgeschlagen", "engine_unavailable": "{engine} ist nicht verfügbar",
        "engine_unavailable_info": "Die {engine}-Engine ist nicht installiert oder konnte nicht geladen werden.\n\nVersuche:\n• {engine} in den Einstellungen wählen und das lokale Paket installieren\n• Eine andere OCR-Engine wählen",
        "engine_unreliable": "{engine} hat keinen zuverlässigen Text gefunden", "engine_unreliable_info": "{engine} hat Text nicht mit ausreichender Sicherheit erkannt.\n\nVersuche:\n• Erkennungssprache prüfen\n• Einen engeren, kontrastreicheren Bereich auswählen\n• Eine andere OCR-Engine wählen",
        "auto_unreliable": "Text wurde nicht zuverlässig erkannt", "auto_unreliable_info": "Schwache Ergebnisse wurden gefiltert, damit kein Rauschen übersetzt wird.\n\nVersuche:\n• Den Textbereich genauer auswählen\n• Die konkrete Ausgangssprache wählen\n• Eine andere OCR-Engine verwenden oder das Windows-OCR-Paket installieren",
        "not_recognized": "😔 Text nicht erkannt", "not_recognized_info": "Versuche:\n• Einen Bereich mit größerem Text auswählen\n• Auf guten Kontrast achten\n• Eine andere OCR-Engine wählen",
        "translate": "Übersetzen", "ocr_init_failed": "OCR konnte nicht gestartet werden", "screen_no_text": "Auf dem Bildschirm wurde kein Text erkannt",
        "translation_failed": "Übersetzung fehlgeschlagen", "translating_screen": "Bildschirm wird übersetzt...", "fullscreen_hint": "Esc / Rechtsklick — schließen",
        "no_installed_languages": "Keine OCR-Sprachen installiert",
        "no_installed_translation_pairs": "Keine Übersetzungsrichtungen installiert",
        "tess_language_missing": "Tesseract: Das Sprachpaket für {language} ist nicht installiert.",
        "install_languages_first": "Installiere zuerst eine Sprache unter Einstellungen → Sprachpakete.",
        "language_packages": "Sprachpakete",
        "swap_languages": "Sprachen tauschen",
        "source_language": "Erkennungssprache",
        "target_language": "Übersetzungssprache",
    },
    "fr": {
        "tess_download_data": "Tesseract : téléchargement des données de langue {language}...", "tess_downloading": "Tesseract : téléchargement de {language}... {percent}%",
        "tess_ready": "Tesseract : les données de {language} sont prêtes", "tess_retrying": "Tesseract : nouvelle tentative de téléchargement de {language} ({attempt}/{total})...", "recognizing": "Reconnaissance du texte...",
        "win_missing_title": "Module Windows OCR manquant", "win_unavailable": "Windows OCR n’est pas disponible actuellement.",
        "win_components": "Les composants Windows OCR n’ont pas pu être chargés. L’application peut continuer avec Tesseract s’il est installé.",
        "win_unsupported": "Windows OCR ne prend pas en charge : {language} ({tag}).", "win_pack": "Le module de langue Windows OCR n’est probablement pas installé. Ouvrez les paramètres de langue de Windows et ajoutez la langue requise.",
        "win_continue": "La reconnaissance va continuer avec Tesseract.", "win_stopped": "Tesseract est introuvable ; la reconnaissance pour cette langue est arrêtée.",
        "open_windows": "Ouvrir les paramètres Windows", "continue_tesseract": "Continuer avec Tesseract", "close": "Fermer",
        "recognition_failed": "Échec de la reconnaissance", "engine_unavailable": "{engine} n’est pas disponible",
        "engine_unavailable_info": "Le moteur {engine} n’est pas installé ou n’a pas pu être chargé.\n\nEssayez :\n• Choisir {engine} dans les paramètres et installer le paquet local\n• Choisir un autre moteur OCR",
        "engine_unreliable": "{engine} n’a pas trouvé de texte fiable", "engine_unreliable_info": "{engine} n’a pas détecté de texte avec une confiance suffisante.\n\nEssayez :\n• Vérifier la langue de reconnaissance\n• Sélectionner une zone plus précise et contrastée\n• Changer de moteur OCR",
        "auto_unreliable": "Le texte n’a pas été reconnu de façon fiable", "auto_unreliable_info": "Les résultats faibles ont été filtrés pour ne pas envoyer de bruit au traducteur.\n\nEssayez :\n• Sélectionner la zone plus précisément\n• Choisir la langue source exacte\n• Utiliser un autre moteur OCR ou installer le module Windows OCR",
        "not_recognized": "😔 Texte non reconnu", "not_recognized_info": "Essayez :\n• Sélectionner une zone avec un texte plus grand\n• Vérifier le contraste\n• Choisir un autre moteur OCR",
        "translate": "Traduire", "ocr_init_failed": "Impossible de démarrer l’OCR", "screen_no_text": "Aucun texte reconnu à l’écran",
        "translation_failed": "Échec de la traduction", "translating_screen": "Traduction de l’écran...", "fullscreen_hint": "Échap / Clic droit — fermer",
        "no_installed_languages": "Aucune langue OCR installée",
        "no_installed_translation_pairs": "Aucune direction de traduction installée",
        "tess_language_missing": "Tesseract : le module de langue {language} n’est pas installé.",
        "install_languages_first": "Installez d’abord une langue dans Réglages → Modules de langue.",
        "language_packages": "Modules de langue",
        "swap_languages": "Inverser les langues",
        "source_language": "Langue de reconnaissance",
        "target_language": "Langue de traduction",
    },
    "zh": {
        "tess_download_data": "Tesseract：正在下载 {language} 语言数据...", "tess_downloading": "Tesseract：正在下载 {language}... {percent}%",
        "tess_ready": "Tesseract：{language} 语言数据已就绪", "tess_retrying": "Tesseract：正在重试下载 {language}（{attempt}/{total}）…", "recognizing": "正在识别文本...",
        "win_missing_title": "缺少 Windows OCR 语言包", "win_unavailable": "Windows OCR 当前不可用。",
        "win_components": "Windows OCR 组件加载失败。如果已安装 Tesseract，应用可以继续使用它。",
        "win_unsupported": "Windows OCR 不支持：{language}（{tag}）。", "win_pack": "可能尚未安装 Windows OCR 语言包。你可以打开 Windows 语言设置并添加所需语言。",
        "win_continue": "现在将使用 Tesseract 继续识别。", "win_stopped": "未找到 Tesseract，因此已停止识别此语言。",
        "open_windows": "打开 Windows 设置", "continue_tesseract": "使用 Tesseract 继续", "close": "关闭",
        "recognition_failed": "识别失败", "engine_unavailable": "{engine} 不可用",
        "engine_unavailable_info": "{engine} 引擎未安装或加载失败。\n\n请尝试：\n• 在设置中选择 {engine} 并安装本地包\n• 选择其他 OCR 引擎",
        "engine_unreliable": "{engine} 未找到可靠文本", "engine_unreliable_info": "{engine} 未以足够置信度检测到文本。\n\n请尝试：\n• 检查所选识别语言\n• 更精确地选择高对比度区域\n• 切换到其他 OCR 引擎",
        "auto_unreliable": "未能可靠识别文本", "auto_unreliable_info": "已过滤置信度较低的结果，以免向翻译器发送噪声。\n\n请尝试：\n• 更精确地选择文本区域\n• 选择具体的源语言\n• 使用其他 OCR 引擎或安装 Windows OCR 语言包",
        "not_recognized": "😔 未识别到文本", "not_recognized_info": "请尝试：\n• 选择字号更大的文本区域\n• 确保文本对比度良好\n• 在设置中选择其他 OCR 引擎",
        "translate": "翻译", "ocr_init_failed": "OCR 初始化失败", "screen_no_text": "未识别到屏幕文字",
        "translation_failed": "翻译失败", "translating_screen": "正在翻译屏幕...", "fullscreen_hint": "Esc / 右键 — 关闭",
        "no_installed_languages": "未安装 OCR 语言",
        "no_installed_translation_pairs": "未安装翻译方向",
        "tess_language_missing": "Tesseract：未安装{language}语言包。",
        "install_languages_first": "请先在设置 → 语言包中安装语言。",
        "language_packages": "语言包",
        "swap_languages": "交换语言",
        "source_language": "识别语言",
        "target_language": "翻译语言",
    },

    'pt': {'tess_download_data': 'Tesseract: baixando dados de idioma {language}...',
     'tess_downloading': 'Tesseract: baixando {language}... {percent}%',
     'tess_ready': 'Tesseract: Os dados do idioma {language} estão prontos',
     'tess_retrying': 'Tesseract: tentando novamente o download do {language} ({attempt}/{total})...',
     'recognizing': 'Reconhecendo texto...',
     'win_missing_title': 'PacoteWindows OCR ausente',
     'win_unavailable': 'Windows OCR não está disponível no momento.',
     'win_components': 'Falha ao carregar componentesWindows OCR. O aplicativo pode continuar com '
                       'Tesseract se estiver instalado.',
     'win_unsupported': 'Windows OCR não suporta: {language} ({tag}).',
     'win_pack': 'O pacote de idiomas Windows OCR provavelmente não está instalado. Você pode abrir as '
                 'configurações de idioma Windows e adicionar o idioma necessário.',
     'win_continue': 'O reconhecimento continuará com Tesseract agora.',
     'win_stopped': 'Tesseract não foi encontrado, portanto o reconhecimento deste idioma foi '
                    'interrompido.',
     'open_windows': 'Abra as configurações do Windows',
     'continue_tesseract': 'Continuar com Tesseract',
     'close': 'Fechar',
     'recognition_failed': 'Falha no reconhecimento',
     'engine_unavailable': '{engine} não está disponível',
     'engine_unavailable_info': 'O mecanismo {engine} não está instalado ou falhou ao carregar.\n'
                                '\n'
                                'Tente:\n'
                                '• Escolha {engine} nas configurações e instale o pacote local\n'
                                '• Escolha outro mecanismo de OCR nas configurações',
     'engine_unreliable': '{engine} não encontrou texto confiável',
     'engine_unreliable_info': '{engine} não detectou texto com confiança suficiente.\n'
                               '\n'
                               'Tente:\n'
                               '• Verifique o idioma de reconhecimento selecionado\n'
                               '• Selecione uma área mais estreita e de maior contraste\n'
                               '• Mude para outro mecanismo de OCR',
     'auto_unreliable': 'O texto não foi reconhecido de forma confiável',
     'auto_unreliable_info': 'Os resultados fracos foram filtrados para que o ruído não fosse enviado '
                             'ao tradutor.\n'
                             '\n'
                             'Tente:\n'
                             '• Selecione a área de texto com mais precisão, sem bordas extras ou '
                             'fundo\n'
                             '• Escolha o idioma de origem específico\n'
                             '• Experimente outro mecanismo de OCR ou instale o pacote de idiomas '
                             'Windows OCR',
     'not_recognized': '😔 Texto não reconhecido',
     'not_recognized_info': 'Tente:\n'
                            '• Selecione uma área com texto maior\n'
                            '• Certifique-se de que o texto tenha bom contraste\n'
                            '• Escolha um mecanismo de OCR diferente nas configurações',
     'translate': 'Traduzir',
     'ocr_init_failed': 'Falha na inicialização do OCR',
     'screen_no_text': 'Nenhum texto reconhecido na tela',
     'translation_failed': 'Falha na tradução',
     'translating_screen': 'Traduzindo tela...',
     'fullscreen_hint': 'Esc / clique com o botão direito – fechar',
     'no_installed_languages': 'Nenhum idioma de OCR instalado',
     'no_installed_translation_pairs': 'Nenhum par de tradução instalado',
     'tess_language_missing': 'Tesseract: o pacote de idioma {language} não está instalado.',
     'install_languages_first': 'Instale um idioma primeiro em Configurações → Pacotes de idiomas.',
     'language_packages': 'Pacotes de idiomas',
     'swap_languages': 'Trocar idiomas',
     'source_language': 'Idioma do reconhecimento',
     'target_language': 'Idioma de tradução'},
    'it': {'tess_download_data': 'Tesseract: download dei dati della lingua {language}...',
     'tess_downloading': 'Tesseract: download {language}... {percent}%',
     'tess_ready': 'Tesseract: i dati della lingua {language} sono pronti',
     'tess_retrying': 'Tesseract: nuovo tentativo di download di {language} ({attempt}/{total})...',
     'recognizing': 'Riconoscimento del testo...',
     'win_missing_title': 'PacchettoWindows OCR mancante',
     'win_unavailable': 'Windows OCR non è disponibile al momento.',
     'win_components': "Impossibile caricare i componentiWindows OCR. L'app può continuare con "
                       'Tesseract se è installata.',
     'win_unsupported': 'Windows OCR non supporta: {language} ({tag}).',
     'win_pack': 'Probabilmente il pacchetto lingua Windows OCR non è installato. È possibile aprire '
                 'le impostazioni della lingua Windows e aggiungere la lingua richiesta.',
     'win_continue': 'Il riconoscimento continuerà ora con Tesseract.',
     'win_stopped': 'Tesseract non è stato trovato, quindi il riconoscimento di questa lingua viene '
                    'interrotto.',
     'open_windows': 'Apri le impostazioni Windows',
     'continue_tesseract': 'Continuare con Tesseract',
     'close': 'Chiudi',
     'recognition_failed': 'Il riconoscimento non è riuscito',
     'engine_unavailable': '{engine} non è disponibile',
     'engine_unavailable_info': 'Il motore {engine} non è installato o non è stato caricato.\n'
                                '\n'
                                'Prova:\n'
                                '• Scegli {engine} nelle impostazioni e installa il pacchetto locale\n'
                                '• Scegli un altro motore OCR nelle impostazioni',
     'engine_unreliable': '{engine} non ha trovato testo affidabile',
     'engine_unreliable_info': '{engine} non ha rilevato il testo con sufficiente sicurezza.\n'
                               '\n'
                               'Prova:\n'
                               '• Controlla la lingua di riconoscimento selezionata\n'
                               "• Seleziona un'area più ristretta e con contrasto più elevato\n"
                               '• Passa a un altro motore OCR',
     'auto_unreliable': 'Il testo non è stato riconosciuto in modo affidabile',
     'auto_unreliable_info': 'I risultati deboli sono stati filtrati in modo che il rumore non venga '
                             'inviato al traduttore.\n'
                             '\n'
                             'Prova:\n'
                             "• Seleziona l'area di testo in modo più stretto, senza bordi o sfondo "
                             'aggiuntivi\n'
                             '• Scegli la lingua di origine specifica\n'
                             '• Prova un altro motore OCR o installa il pacchetto lingua Windows OCR',
     'not_recognized': '😔 Testo non riconosciuto',
     'not_recognized_info': 'Prova:\n'
                            "• Seleziona un'area con testo più grande\n"
                            '• Assicurati che il testo abbia un buon contrasto\n'
                            '• Scegli un motore OCR diverso nelle impostazioni',
     'translate': 'Traduci',
     'ocr_init_failed': "Inizializzazione dell'OCR non riuscita",
     'screen_no_text': 'Nessun testo riconosciuto sullo schermo',
     'translation_failed': 'Traduzione fallita',
     'translating_screen': 'Traduzione della schermata in corso...',
     'fullscreen_hint': 'Esc/clic destro: chiudi',
     'no_installed_languages': 'Nessuna lingua OCR installata',
     'no_installed_translation_pairs': 'Nessuna coppia di traduzione installata',
     'tess_language_missing': 'Tesseract: il pacchetto di lingua {language} non è installato.',
     'install_languages_first': 'Installare prima una lingua in Impostazioni → Pacchetti lingua.',
     'language_packages': 'Pacchetti lingua',
     'swap_languages': 'Scambiare le lingue',
     'source_language': 'Lingua di riconoscimento',
     'target_language': 'Lingua di traduzione'},

    'ar': {'tess_download_data': 'Tesseract: جارٍ تنزيل بيانات اللغة {language}...',
     'tess_downloading': 'Tesseract: جارٍ تنزيل {language}... {percent}%',
     'tess_ready': 'Tesseract: بيانات اللغة {language} جاهزة',
     'tess_retrying': 'Tesseract: إعادة محاولة تنزيل {language} \u200f({attempt}/{total})...',
     'recognizing': 'جارٍ التعرف على النص...',
     'win_missing_title': 'حزمة Windows OCR مفقودة',
     'win_unavailable': 'Windows OCR غير متاح حاليًا.',
     'win_components': 'تعذر تحميل مكونات Windows OCR. يمكن للتطبيق المتابعة باستخدام Tesseract إذا '
                       'كان مثبتًا.',
     'win_unsupported': 'لا يدعم Windows OCR اللغة: {language} \u200f({tag}).',
     'win_pack': 'ربما لم تُثبّت حزمة لغة Windows OCR. يمكنك فتح إعدادات لغة Windows وإضافة اللغة '
                 'المطلوبة.',
     'win_continue': 'ستتم متابعة التعرف على النص باستخدام Tesseract الآن.',
     'win_stopped': 'لم يُعثر على Tesseract، ولذلك توقف التعرف على النص لهذه اللغة.',
     'open_windows': 'فتح إعدادات Windows',
     'continue_tesseract': 'المتابعة باستخدام Tesseract',
     'close': 'إغلاق',
     'recognition_failed': 'فشل التعرف على النص',
     'engine_unavailable': 'المحرك {engine} غير متاح',
     'engine_unavailable_info': 'المحرك {engine} غير مثبت أو تعذر تحميله.\n'
                                '\n'
                                'جرّب:\n'
                                '• اختيار {engine} في الإعدادات وتثبيت الحزمة المحلية\n'
                                '• اختيار محرك آخر للتعرف على النص في الإعدادات',
     'engine_unreliable': 'لم يعثر {engine} على نص موثوق',
     'engine_unreliable_info': 'لم يكتشف {engine} نصًا بدرجة ثقة كافية.\n'
                               '\n'
                               'جرّب:\n'
                               '• التحقق من لغة التعرف المختارة\n'
                               '• تحديد منطقة أدق وذات تباين أعلى\n'
                               '• اختيار محرك آخر للتعرف على النص',
     'auto_unreliable': 'لم يتم التعرف على النص بدقة كافية',
     'auto_unreliable_info': 'تم استبعاد النتائج الضعيفة حتى لا تُرسل الضوضاء إلى المترجم.\n'
                             '\n'
                             'جرّب:\n'
                             '• تحديد النص بدقة أكبر دون حدود أو خلفية إضافية\n'
                             '• اختيار لغة المصدر المحددة\n'
                             '• تجربة محرك آخر أو تثبيت حزمة لغة Windows OCR',
     'not_recognized': '😔 لم يتم التعرف على النص',
     'not_recognized_info': 'جرّب:\n'
                            '• تحديد منطقة تحتوي نصًا أكبر\n'
                            '• التأكد من وضوح التباين في النص\n'
                            '• اختيار محرك آخر للتعرف على النص في الإعدادات',
     'translate': 'ترجمة',
     'ocr_init_failed': 'فشلت تهيئة التعرف على النص',
     'screen_no_text': 'لم يتم التعرف على أي نص على الشاشة',
     'translation_failed': 'تعذّرت الترجمة',
     'translating_screen': 'جارٍ ترجمة الشاشة...',
     'fullscreen_hint': 'Esc / زر الفأرة الأيمن — إغلاق',
     'no_installed_languages': 'لا توجد لغات مثبتة للتعرف على النص',
     'no_installed_translation_pairs': 'لا توجد أزواج ترجمة مثبتة',
     'tess_language_missing': 'Tesseract: حزمة اللغة {language} غير مثبّتة.',
     'install_languages_first': 'ثبّت لغة أولًا من الإعدادات ← حزم اللغات.',
     'language_packages': 'حزم اللغات',
     'swap_languages': 'تبديل اللغتين',
     'source_language': 'لغة التعرف على النص',
     'target_language': 'لغة الترجمة'},

    'tr': {'tess_download_data': 'Tesseract: {language} dil verisi indiriliyor...',
     'tess_downloading': 'Tesseract: {language} indiriliyor... %{percent}',
     'tess_ready': 'Tesseract: {language} dil verisi hazır',
     'tess_retrying': 'Tesseract: {language} indirmesi yeniden deneniyor ({attempt}/{total})...',
     'recognizing': 'Metin tanınıyor...',
     'win_missing_title': 'Windows OCR paketi eksik',
     'win_unavailable': 'Windows OCR şu anda kullanılamıyor.',
     'win_components': 'Windows OCR bileşenleri yüklenemedi. Kuruluysa Tesseract ile devam edilebilir.',
     'win_unsupported': 'Windows OCR desteklemiyor: {language} ({tag}).',
     'win_pack': 'Windows OCR dil paketi muhtemelen kurulu değil. Windows dil ayarlarını açıp gerekli '
                 'dili ekleyebilirsiniz.',
     'win_continue': 'Tanıma şimdi Tesseract ile sürecek.',
     'win_stopped': 'Tesseract bulunamadı; bu dilin tanıması durduruldu.',
     'open_windows': 'Windows ayarlarını aç',
     'continue_tesseract': 'Tesseract ile devam et',
     'close': 'Kapat',
     'recognition_failed': 'Tanıma başarısız',
     'engine_unavailable': '{engine} kullanılamıyor',
     'engine_unavailable_info': '{engine} kurulu değil veya yüklenemedi.\n'
                                '\n'
                                'Deneyin:\n'
                                '• Ayarlardan {engine} seçip yerel paketi kurun\n'
                                '• Ayarlardan başka OCR motoru seçin',
     'engine_unreliable': '{engine} güvenilir metin bulamadı',
     'engine_unreliable_info': '{engine} yeterli güvenle metin algılayamadı.\n'
                               '\n'
                               'Deneyin:\n'
                               '• Seçili tanıma dilini kontrol edin\n'
                               '• Daha dar ve yüksek kontrastlı alan seçin\n'
                               '• Başka OCR motoruna geçin',
     'auto_unreliable': 'Metin güvenilir biçimde tanınamadı',
     'auto_unreliable_info': 'Gürültü çevirmene gönderilmesin diye zayıf sonuçlar elendi.\n'
                             '\n'
                             'Deneyin:\n'
                             '• Kenarlık ve arka planı almadan metni daha dar seçin\n'
                             '• Belirli kaynak dili seçin\n'
                             '• Başka OCR motorunu deneyin veya Windows OCR dil paketini kurun',
     'not_recognized': '😔 Metin tanınamadı',
     'not_recognized_info': 'Deneyin:\n'
                            '• Daha büyük yazılı alan seçin\n'
                            '• Metin kontrastını kontrol edin\n'
                            '• Ayarlardan başka OCR motoru seçin',
     'translate': 'Çevir',
     'ocr_init_failed': 'OCR başlatılamadı',
     'screen_no_text': 'Ekranda metin tanınamadı',
     'translation_failed': 'Çeviri başarısız',
     'translating_screen': 'Ekran çevriliyor...',
     'fullscreen_hint': 'Esc / Sağ tık — kapat',
     'no_installed_languages': 'Kurulu OCR dili yok',
     'no_installed_translation_pairs': 'Kurulu çeviri çifti yok',
     'tess_language_missing': 'Tesseract: {language} dil paketi yüklü değil.',
     'install_languages_first': 'Önce Ayarlar → Dil paketleri bölümünden dil kurun.',
     'language_packages': 'Dil paketleri',
     'swap_languages': 'Dilleri değiştir',
     'source_language': 'Tanıma dili',
     'target_language': 'Çeviri dili'},
    'hi': {'tess_download_data': 'Tesseract: {language} भाषा डेटा डाउनलोड हो रहा है...',
     'tess_downloading': 'Tesseract: {language} डाउनलोड हो रहा है... {percent}%',
     'tess_ready': 'Tesseract: {language} भाषा डेटा तैयार है',
     'tess_retrying': 'Tesseract: {language} डाउनलोड फिर आज़मा रहा है ({attempt}/{total})...',
     'recognizing': 'टेक्स्ट पहचाना जा रहा है...',
     'win_missing_title': 'Windows OCR पैकेज नहीं है',
     'win_unavailable': 'Windows OCR अभी उपलब्ध नहीं है।',
     'win_components': 'Windows OCR घटक लोड नहीं हुए। इंस्टॉल हो तो ऐप Tesseract से जारी रख सकता है।',
     'win_unsupported': 'Windows OCR में समर्थित नहीं: {language} ({tag})।',
     'win_pack': 'शायद Windows OCR भाषा पैकेज इंस्टॉल नहीं है। Windows भाषा सेटिंग्स खोलकर ज़रूरी भाषा '
                 'जोड़ें।',
     'win_continue': 'अब पहचान Tesseract से जारी रहेगी।',
     'win_stopped': 'Tesseract नहीं मिला, इसलिए इस भाषा की पहचान रोक दी गई।',
     'open_windows': 'Windows सेटिंग्स खोलें',
     'continue_tesseract': 'Tesseract से जारी रखें',
     'close': 'बंद करें',
     'recognition_failed': 'पहचान विफल',
     'engine_unavailable': '{engine} उपलब्ध नहीं है',
     'engine_unavailable_info': '{engine} इंस्टॉल नहीं है या लोड नहीं हुआ।\n'
                                '\n'
                                'आज़माएँ:\n'
                                '• सेटिंग्स में {engine} चुनकर स्थानीय पैकेज इंस्टॉल करें\n'
                                '• सेटिंग्स में दूसरा OCR इंजन चुनें',
     'engine_unreliable': '{engine} को विश्वसनीय टेक्स्ट नहीं मिला',
     'engine_unreliable_info': '{engine} पर्याप्त विश्वास से टेक्स्ट नहीं पहचान सका।\n'
                               '\n'
                               'आज़माएँ:\n'
                               '• चुनी पहचान भाषा जाँचें\n'
                               '• छोटा, स्पष्ट क्षेत्र चुनें\n'
                               '• दूसरा OCR इंजन चुनें',
     'auto_unreliable': 'टेक्स्ट विश्वसनीय रूप से नहीं पहचाना गया',
     'auto_unreliable_info': 'गलत टेक्स्ट अनुवादक को न जाए, इसलिए कमज़ोर परिणाम हटाए गए।\n'
                             '\n'
                             'आज़माएँ:\n'
                             '• अतिरिक्त किनारों और पृष्ठभूमि के बिना टेक्स्ट चुनें\n'
                             '• स्रोत भाषा तय करें\n'
                             '• दूसरा OCR इंजन आज़माएँ या Windows OCR भाषा पैकेज इंस्टॉल करें',
     'not_recognized': '😔 टेक्स्ट पहचाना नहीं गया',
     'not_recognized_info': 'आज़माएँ:\n'
                            '• बड़े टेक्स्ट वाला क्षेत्र चुनें\n'
                            '• टेक्स्ट का कॉन्ट्रास्ट जाँचें\n'
                            '• सेटिंग्स में दूसरा OCR इंजन चुनें',
     'translate': 'अनुवाद करें',
     'ocr_init_failed': 'OCR शुरू नहीं हुआ',
     'screen_no_text': 'स्क्रीन पर टेक्स्ट नहीं मिला',
     'translation_failed': 'अनुवाद विफल',
     'translating_screen': 'स्क्रीन अनुवाद हो रहा है...',
     'fullscreen_hint': 'Esc / दायाँ क्लिक — बंद करें',
     'no_installed_languages': 'OCR भाषाएँ इंस्टॉल नहीं हैं',
     'no_installed_translation_pairs': 'अनुवाद जोड़ियाँ इंस्टॉल नहीं हैं',
     'tess_language_missing': 'Tesseract: {language} का भाषा पैक इंस्टॉल नहीं है।',
     'install_languages_first': 'पहले सेटिंग्स → भाषा पैकेज में भाषा इंस्टॉल करें।',
     'language_packages': 'भाषा पैकेज',
     'swap_languages': 'भाषाएँ अदलें',
     'source_language': 'पहचान की भाषा',
     'target_language': 'अनुवाद की भाषा'},
    'id': {'tess_download_data': 'Tesseract: mengunduh data bahasa {language}...',
     'tess_downloading': 'Tesseract: mengunduh {language}... {percent}%',
     'tess_ready': 'Tesseract: data bahasa {language} siap',
     'tess_retrying': 'Tesseract: mencoba lagi unduhan {language} ({attempt}/{total})...',
     'recognizing': 'Mengenali teks...',
     'win_missing_title': 'Paket Windows OCR belum ada',
     'win_unavailable': 'Windows OCR saat ini tidak tersedia.',
     'win_components': 'Komponen Windows OCR gagal dimuat. Aplikasi dapat memakai Tesseract jika '
                       'terpasang.',
     'win_unsupported': 'Windows OCR tidak mendukung: {language} ({tag}).',
     'win_pack': 'Paket bahasa Windows OCR mungkin belum terpasang. Buka pengaturan bahasa Windows dan '
                 'tambahkan bahasa yang diperlukan.',
     'win_continue': 'Pengenalan dilanjutkan dengan Tesseract.',
     'win_stopped': 'Tesseract tidak ditemukan, jadi pengenalan bahasa ini dihentikan.',
     'open_windows': 'Buka pengaturan Windows',
     'continue_tesseract': 'Lanjut dengan Tesseract',
     'close': 'Tutup',
     'recognition_failed': 'Pengenalan gagal',
     'engine_unavailable': '{engine} tidak tersedia',
     'engine_unavailable_info': 'Mesin {engine} belum terpasang atau gagal dimuat.\n'
                                '\n'
                                'Coba:\n'
                                '• Pilih {engine} di pengaturan dan pasang paket lokal\n'
                                '• Pilih mesin OCR lain di pengaturan',
     'engine_unreliable': '{engine} tidak menemukan teks yang meyakinkan',
     'engine_unreliable_info': '{engine} tidak mendeteksi teks dengan keyakinan cukup.\n'
                               '\n'
                               'Coba:\n'
                               '• Periksa bahasa pengenalan\n'
                               '• Pilih area lebih rapat dengan kontras tinggi\n'
                               '• Ganti mesin OCR',
     'auto_unreliable': 'Teks tidak dikenali dengan meyakinkan',
     'auto_unreliable_info': 'Hasil lemah disaring agar derau tidak dikirim ke penerjemah.\n'
                             '\n'
                             'Coba:\n'
                             '• Pilih area teks lebih rapat tanpa bingkai atau latar ekstra\n'
                             '• Pilih bahasa sumber tertentu\n'
                             '• Coba mesin OCR lain atau pasang paket bahasa Windows OCR',
     'not_recognized': '😔 Teks tidak dikenali',
     'not_recognized_info': 'Coba:\n'
                            '• Pilih area dengan teks lebih besar\n'
                            '• Pastikan kontras teks baik\n'
                            '• Pilih mesin OCR lain di pengaturan',
     'translate': 'Terjemahkan',
     'ocr_init_failed': 'Inisialisasi OCR gagal',
     'screen_no_text': 'Tidak ada teks dikenali di layar',
     'translation_failed': 'Terjemahan gagal',
     'translating_screen': 'Menerjemahkan layar...',
     'fullscreen_hint': 'Esc / Klik kanan — tutup',
     'no_installed_languages': 'Tidak ada bahasa OCR terpasang',
     'no_installed_translation_pairs': 'Tidak ada pasangan terjemahan terpasang',
     'tess_language_missing': 'Tesseract: paket bahasa {language} belum terpasang.',
     'install_languages_first': 'Pasang bahasa terlebih dahulu di Pengaturan → Paket bahasa.',
     'language_packages': 'Paket bahasa',
     'swap_languages': 'Tukar bahasa',
     'source_language': 'Bahasa pengenalan',
     'target_language': 'Bahasa terjemahan'},
}


def ocr_ui_text(lang, key, **values):
    texts = OCR_UI_TEXT.get(lang, OCR_UI_TEXT["en"])
    template = texts.get(key, OCR_UI_TEXT["en"].get(key, key))
    return template.format(**values)

if sys.platform == "win32":
    import ctypes

try:
    import pyperclip
except Exception:
    class _PyperclipFallback:
        @staticmethod
        def copy(text):
            try:
                app = QApplication.instance()
                if app is not None:
                    app.clipboard().setText(str(text))
            except Exception:
                return

        @staticmethod
        def paste():
            try:
                app = QApplication.instance()
                if app is not None:
                    return app.clipboard().text()
            except Exception:
                return ""

    pyperclip = _PyperclipFallback

# Настройка логирования в файл для диагностики
def get_log_dir():
    base_dir = portable_paths.portable_base_dir()
    log_dir = os.path.join(base_dir, "data", "logs")
    os.makedirs(log_dir, exist_ok=True)
    return log_dir

def get_log_path():
    return os.path.join(get_log_dir(), "ocr_debug.log")

def get_debug_artifact_dir():
    artifact_dir = os.path.join(get_log_dir(), "ocr_artifacts")
    os.makedirs(artifact_dir, exist_ok=True)
    return artifact_dir

_debug_log_path = None
_OCR_LOGGER = logging.getLogger("clickntranslate.ocr")

def _setup_ocr_diagnostics_logging():
    global _debug_log_path
    root = logging.getLogger()
    # Global DEBUG also enables HTTP libraries, whose request URLs can contain
    # source text. Keep detailed diagnostics scoped to our named OCR logger.
    root.setLevel(logging.INFO)
    _OCR_LOGGER.setLevel(logging.DEBUG)
    formatter = logging.Formatter(
        "%(asctime)s.%(msecs)03d [%(levelname)s] [%(threadName)s] "
        "%(name)s:%(lineno)d - %(message)s",
        "%Y-%m-%d %H:%M:%S",
    )
    if not any(getattr(handler, "_clickntranslate_ocr_file", False) for handler in root.handlers):
        try:
            log_path = get_log_path()
            file_handler = logging.handlers.RotatingFileHandler(
                log_path,
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
        except OSError as error:
            # Diagnostics must not prevent OCR from starting on a read-only
            # install, a full disk, or a temporarily locked log file.
            _OCR_LOGGER.warning("OCR file diagnostics unavailable: %s", error)
            logging.captureWarnings(True)
            return False
        _debug_log_path = log_path
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        file_handler._clickntranslate_ocr_file = True
        root.addHandler(file_handler)
    logging.captureWarnings(True)
    return True


def close_ocr_diagnostics_logging():
    """Release the rotating log so Clear cache can remove it on Windows."""
    root = logging.getLogger()
    for handler in list(root.handlers):
        if not getattr(handler, "_clickntranslate_ocr_file", False):
            continue
        root.removeHandler(handler)
        try:
            handler.flush()
        finally:
            handler.close()


def reopen_ocr_diagnostics_logging():
    """Restore diagnostics after a complete cache cleanup."""
    _setup_ocr_diagnostics_logging()

def debug_log(msg):
    _OCR_LOGGER.debug(str(msg))

_setup_ocr_diagnostics_logging()
debug_log(f"OCR diagnostics log initialized: {_debug_log_path}")

# Явные импорты winrt для PyInstaller (должны быть до использования)
_WINRT_AVAILABLE = False
_WINRT_ERROR = None
winrt_collections = None  # Будет загружен лениво

try:
    debug_log("Trying to import winrt...")
    import winrt
    debug_log(f"winrt imported: {winrt}")
    debug_log(f"winrt location: {getattr(winrt, '__file__', 'N/A')}")

    debug_log("Trying to import winrt.windows.media.ocr...")
    import winrt.windows.media.ocr as winrt_ocr
    debug_log(f"winrt_ocr imported: {winrt_ocr}")

    debug_log("Trying to import winrt.windows.globalization...")
    import winrt.windows.globalization as winrt_glob
    debug_log(f"winrt_glob imported: {winrt_glob}")

    debug_log("Trying to import winrt.windows.graphics.imaging...")
    import winrt.windows.graphics.imaging as winrt_imaging
    debug_log(f"winrt_imaging imported: {winrt_imaging}")

    debug_log("Trying to import winrt.windows.storage.streams...")
    import winrt.windows.storage.streams as winrt_streams
    debug_log(f"winrt_streams imported: {winrt_streams}")

    debug_log("Trying to import winrt.windows.foundation...")
    import winrt.windows.foundation as winrt_foundation
    debug_log(f"winrt_foundation imported: {winrt_foundation}")

    # collections импортируем опционально (используется лениво)
    try:
        debug_log("Trying to import winrt.windows.foundation.collections...")
        import winrt.windows.foundation.collections as winrt_collections
        debug_log(f"winrt_collections imported: {winrt_collections}")
    except ImportError:
        debug_log("winrt.windows.foundation.collections not available at startup (will try lazy load)")

    _WINRT_AVAILABLE = True
    debug_log("SUCCESS: Core winrt modules imported!")
except ImportError as e:
    _WINRT_ERROR = str(e)
    debug_log(f"IMPORT ERROR: {e}")
    import traceback
    debug_log(traceback.format_exc())
except Exception as e:
    _WINRT_ERROR = str(e)
    debug_log(f"EXCEPTION: {e}")
    import traceback
    debug_log(traceback.format_exc())

debug_log(f"_WINRT_AVAILABLE = {_WINRT_AVAILABLE}")

# Ленивый импорт для избежания циклического импорта
# from main import save_copy_history, show_translation_dialog

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    from project_paths import resource_root
    return os.path.join(resource_root(), relative_path)


_QT_ICON_CACHE = {}


def _cached_qt_icon(relative_path):
    """Load immutable UI icons once instead of decoding them per overlay."""
    normalized_path = str(relative_path or "").replace("\\", "/")
    icon = _QT_ICON_CACHE.get(normalized_path)
    if icon is None:
        from icon_rendering import load_icon
        icon = load_icon(resource_path(normalized_path))
        _QT_ICON_CACHE[normalized_path] = icon
    return icon

def get_app_dir():
    if hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(sys.argv[0]))

def get_portable_dir():
    """Directory next to the exe for portable data."""
    return portable_paths.portable_base_dir()

def get_data_file(filename):
    data_dir = os.path.join(get_portable_dir(), "data")
    if not os.path.isdir(data_dir):
        os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, filename)

_ocr_session_sequence = count()


def _new_ocr_session_id(mode):
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    return f"{timestamp}-{mode}-{os.getpid()}-{next(_ocr_session_sequence)}"

def _rect_to_text(rect):
    if rect is None:
        return "None"
    return f"x={rect.x()}, y={rect.y()}, w={rect.width()}, h={rect.height()}"

def _point_to_text(point):
    if point is None:
        return "None"
    return f"x={point.x()}, y={point.y()}"

def _screen_to_text(screen):
    if screen is None:
        return "None"
    try:
        return (
            f"name={screen.name()!r}, geometry=({_rect_to_text(screen.geometry())}), "
            f"available=({_rect_to_text(screen.availableGeometry())}), "
            f"dpr={screen.devicePixelRatio():.3f}, "
            f"logicalDpi={screen.logicalDotsPerInch():.1f}, "
            f"physicalDpi={screen.physicalDotsPerInch():.1f}"
        )
    except Exception as e:
        return f"<screen describe failed: {e}>"

def _text_preview(text, limit=180):
    text = str(text or "")
    if not _ocr_debug_artifacts_enabled():
        return f"<redacted; {len(text)} chars>"
    text = text.replace("\r", "\\r").replace("\n", "\\n")
    if len(text) > limit:
        return text[:limit] + "..."
    return text

def _log_ocr_exception(context, error):
    """Keep provider/source text out of persistent diagnostics by default."""
    if _ocr_debug_artifacts_enabled():
        logging.error("%s: %s", context, error,
                      exc_info=(type(error), error, error.__traceback__))
    else:
        logging.error("%s: %s", context, type(error).__name__)

_RANK_ATTACHED_MARKS = ContextVar('selection_mark_scoring', default=False)


def _score_recognized_text(text):
    text = str(text or "").strip()
    if not text:
        return float("-inf")
    if _BAND_READER and _RANK_ATTACHED_MARKS.get():
        from ocr_line_marks import ranking_view
        text = ranking_view(text)
    useful_punctuation = set(".,:;!?/\\-_()[]{}@#%&+=<>$€£¥'\"|")
    alnum = sum(1 for ch in text if ch.isalnum())
    alpha = sum(1 for ch in text if ch.isalpha())
    spaces = sum(1 for ch in text if ch.isspace())
    useful = sum(1 for ch in text if ch in useful_punctuation)
    noise = sum(1 for ch in text if not ch.isalnum() and not ch.isspace() and ch not in useful_punctuation)
    lines = text.count("\n")
    text_len = max(len(text), 1)
    signal_density = (alnum + useful * 0.65 + spaces * 0.25) / text_len
    repeated_noise = sum(1 for left, right in zip(text, text[1:]) if left == right and not left.isalnum())
    return (
        signal_density * 45.0
        + min(alnum, 90) * 1.15
        + alpha * 0.15
        + spaces * 0.12
        + useful * 0.45
        + lines * 0.4
        - noise * 4.0
        - repeated_noise * 1.6
    )

def _tesseract_language_display_name(tess_code, interface_language=None):
    interface_language = interface_language or get_cached_ocr_config().get("interface_language", "en")
    for language in APP_LANGUAGES:
        if language.tesseract_code == tess_code:
            return language.display_name(interface_language)
    return tess_code


# Language data comes straight from the tessdata repository on GitHub and is
# tens of megabytes, so a dropped connection is common enough to retry.
_TESSDATA_DOWNLOAD_ATTEMPTS = 3
_TESSDATA_RETRY_DELAY_SECONDS = 2


def _tesseract_managed_data_dir(tess_cmd):
    """Writable model storage for portable engines and Linux system binaries."""
    tess_dir = os.path.dirname(tess_cmd)
    if platform_support.IS_MAC or platform_support.IS_LINUX:
        from pathlib import Path
        # A system binary can sit next to its own tessdata, including in
        # user-writable Homebrew/Conda prefixes. Those files are read-only to
        # us, just like /usr/share. Do not follow an app symlink outside OCR.
        storage = Path(get_portable_dir()).resolve() / 'ocr'
        binary_dir = Path(tess_dir)
        candidates = [binary_dir / 'tessdata', binary_dir.parent / 'tessdata']
        if platform_support.IS_MAC:
            candidates.insert(0, binary_dir.parent / 'share/tessdata')
        for data in candidates:
            if data.is_dir() and data.resolve().is_relative_to(storage):
                return str(data)
        data = storage / 'tessdata'
        return str(data) if data.resolve().is_relative_to(storage) else ''
    for path in (os.path.join(tess_dir, 'tessdata'), os.path.join(os.path.dirname(tess_dir), 'tessdata')):
        if os.path.isdir(path) and path not in _system_tessdata_dirs():
            return path
    return ''


def _tesseract_model_present(directory, code):
    """--list-langs enumerates filenames, even empty or interrupted downloads."""
    try:
        info = os.stat(os.path.join(directory, code + '.traineddata'))
        return stat.S_ISREG(info.st_mode) and info.st_size > 0
    except OSError:
        return False


def _tesseract_data_directories(tess_cmd):
    from component_runtime import tesseract_generation
    generation = tesseract_generation(tess_cmd) if tess_cmd else None
    if generation:
        return [str(generation[1] / 'runtime/tessdata')]
    tess_dir = os.path.dirname(tess_cmd)
    candidates = [
        os.environ.get('TESSDATA_PREFIX') if platform_support.IS_LINUX or platform_support.IS_MAC else None,
        _tesseract_managed_data_dir(tess_cmd),
        os.path.join(tess_dir, 'tessdata'),
        os.path.join(os.path.dirname(tess_dir), 'tessdata'),
        os.path.join(os.path.dirname(tess_dir), 'share', 'tessdata'),
        os.path.join(get_portable_dir(), 'ocr', 'tessdata'),
        *_system_tessdata_dirs(),
    ]
    return list(dict.fromkeys(path for path in candidates if path and os.path.isdir(path)))


def _prepare_tesseract_data(
    tess_cmd,
    tess_lang,
    status_callback=None,
    cancel_check=None,
    raise_on_error=False,
):
    from component_runtime import tesseract_generation
    if tesseract_generation(tess_cmd):
        # Managed generations are immutable. Downloads/language changes go
        # through the component transaction in the package manager instead.
        data = _configure_installed_tesseract_data(tess_cmd, tess_lang)
        if data:
            return [os.path.join(data, f'{code}.traineddata') for code in tess_lang.split('+') if code]
        raise RuntimeError('Install the required Tesseract language in Language packages.')
    tessdata_dir = _tesseract_managed_data_dir(tess_cmd)
    if tessdata_dir:
        os.makedirs(tessdata_dir, exist_ok=True)
    if not tessdata_dir:
        error = RuntimeError("Tesseract tessdata directory was not found.")
        if raise_on_error:
            raise error
        logging.warning(str(error))
        return []

    prepared = []
    tmp_path = ""
    try:
        import requests
        interface_language = get_cached_ocr_config().get("interface_language", "en")
        for lang_code in [code for code in tess_lang.split("+") if code]:
            if not re.fullmatch(r'[A-Za-z0-9_]+', lang_code):
                raise ValueError(f'Invalid Tesseract language code: {lang_code}')
            fname = f"{lang_code}.traineddata"
            target_path = os.path.join(tessdata_dir, fname)
            if _tesseract_model_present(tessdata_dir, lang_code):
                prepared.append(target_path)
                continue
            if cancel_check and cancel_check():
                return prepared
            url = f"https://github.com/tesseract-ocr/tessdata/raw/main/{fname}"
            display_name = _tesseract_language_display_name(lang_code, interface_language)
            status_text = ocr_ui_text(interface_language, "tess_download_data", language=display_name)
            if status_callback:
                status_callback(status_text)
            logging.info(f"Downloading {fname} into {tessdata_dir} ...")
            tmp_path = target_path + ".tmp"
            # These files are tens of megabytes straight from GitHub, so a single
            # dropped connection used to fail the whole install and the user had
            # to guess that simply retrying would work.  Retry transient network
            # failures here instead.
            canceled = False
            for attempt in range(_TESSDATA_DOWNLOAD_ATTEMPTS):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
                downloaded = 0
                total = 0
                try:
                    with requests.get(url, timeout=180, stream=True) as r:
                        r.raise_for_status()
                        try:
                            total = int((r.headers.get("Content-Length") or "0").strip() or "0")
                        except Exception:
                            total = 0
                        with open(tmp_path, "wb") as f:
                            for chunk in r.iter_content(chunk_size=1024 * 1024):
                                if cancel_check and cancel_check():
                                    canceled = True
                                    break
                                if not chunk:
                                    continue
                                f.write(chunk)
                                downloaded += len(chunk)
                                if status_callback and total > 0:
                                    percent = int(downloaded * 100 / max(total, 1))
                                    status_callback(
                                        ocr_ui_text(
                                            interface_language,
                                            "tess_downloading",
                                            language=display_name,
                                            percent=percent,
                                        )
                                    )
                    if canceled:
                        break
                    # A truncated transfer is the common failure mode and is
                    # worth another attempt rather than an immediate error.
                    if total and downloaded != total:
                        raise RuntimeError(
                            f"Incomplete Tesseract package {fname}: "
                            f"received {downloaded} of {total} bytes."
                        )
                    if not os.path.isfile(tmp_path) or os.path.getsize(tmp_path) <= 0:
                        raise RuntimeError(f"Downloaded Tesseract package {fname} is empty.")
                    break
                except Exception as attempt_error:
                    if cancel_check and cancel_check():
                        canceled = True
                        break
                    if attempt + 1 >= _TESSDATA_DOWNLOAD_ATTEMPTS:
                        raise
                    delay = _TESSDATA_RETRY_DELAY_SECONDS * (attempt + 1)
                    logging.warning(
                        f"Tesseract package {fname} download attempt {attempt + 1} failed "
                        f"({attempt_error}); retrying in {delay}s"
                    )
                    if status_callback:
                        status_callback(
                            ocr_ui_text(
                                interface_language,
                                "tess_retrying",
                                language=display_name,
                                attempt=attempt + 2,
                                total=_TESSDATA_DOWNLOAD_ATTEMPTS,
                            )
                        )
                    time.sleep(delay)
            if canceled:
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
                return prepared
            os.replace(tmp_path, target_path)
            tmp_path = ""
            prepared.append(target_path)
            if status_callback:
                status_callback(ocr_ui_text(interface_language, "tess_ready", language=display_name))
            logging.info(f"{fname} downloaded into {tessdata_dir}")
    except Exception as dl_err:
        if tmp_path:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
        logging.warning(f"Could not prepare Tesseract language data {tess_lang}: {dl_err}")
        if raise_on_error:
            raise
    return prepared


def _system_tessdata_dirs():
    """Where a distribution package keeps its tessdata.

    Debian uses /usr/share/tesseract-ocr/<version>/tessdata, Fedora and Arch use
    /usr/share/tessdata, and Homebrew and /usr/local builds have their own. None
    of these sit next to the binary, which is the only place the portable
    Windows layout has to look.
    """
    if platform_support.IS_WINDOWS:
        return []
    import glob

    directories = []
    for pattern in (
        "/usr/share/tesseract-ocr/*/tessdata",
        "/usr/share/tessdata",
        "/usr/local/share/tessdata",
        "/usr/local/share/tesseract-ocr/*/tessdata",
        "/opt/homebrew/share/tessdata",
        "/var/lib/flatpak/exports/share/tessdata",
    ):
        directories.extend(sorted(glob.glob(pattern), reverse=True))
    return directories


def _configure_installed_tesseract_data(tess_cmd, tess_lang):
    """Resolve the request's data directory, True for binary defaults, or '' if missing."""
    codes = {code for code in str(tess_lang or '').split('+') if code}
    if not codes:
        return ''
    from component_runtime import tesseract_generation
    generation = tesseract_generation(tess_cmd) if tess_cmd else None
    if generation:
        data = generation[1] / 'runtime/tessdata'
        if not codes.issubset(generation[2]['languages']):
            return ''
        return str(data) if all(_tesseract_model_present(data, code) for code in codes) else ''
    candidate_dirs = [
        os.environ.get("TESSDATA_PREFIX", ""),
        *_tesseract_data_directories(tess_cmd),
    ]
    for data_dir in dict.fromkeys(candidate_dirs):
        if data_dir and all(_tesseract_model_present(data_dir, code) for code in codes):
            return data_dir

    # A packaged Tesseract may keep its data somewhere none of those patterns
    # cover. If the binary itself reports the languages it can already find
    # them, and forcing TESSDATA_PREFIX would only break that.
    return True if codes <= _tesseract_reported_languages(tess_cmd) else ''

def _tesseract_psm_order(width, height):
    psm_order = [6]
    if height < 110:
        psm_order = [7, 8, 13, 6, 11]
    elif width < 260 or height < 180:
        psm_order = [6, 7, 8, 13, 11]
    return psm_order


from smart_ocr_config import enabled as _smart_preference


def _smart_ocr_enabled():
    return _smart_preference(_SMART_OCR)


_TESSERACT_REQUEST = ContextVar('tesseract_request', default=(None, None, None))
_SCREEN_READER = sys.platform == 'win32' and os.environ.get('CLICKNTRANSLATE_MULTISCRIPT_OCR') == '1'
_SMART_OCR = (sys.platform in ('win32', 'darwin') and not getattr(sys, 'frozen', False)
              and os.environ.get('CLICKNTRANSLATE_SMART_OCR') == '1')
_BAND_READER = False
if os.environ.get('CLICKNTRANSLATE_OCR_BANDS') == '1':
    from ocr_line_config import ENABLED as _BAND_READER
_SCREEN_LANGUAGES = frozenset(('ar', 'ru', 'en', 'zh', 'ja', 'ko'))
_ARABIC_SCREEN_CHECK = sys.platform == 'win32' and os.environ.get('CLICKNTRANSLATE_ARABIC_SCREEN_CHECK') == '1'


@contextmanager
def _tesseract_model_scope(directory, command, cancel_check):
    # Area and fullscreen jobs can use different binaries and model paths
    # concurrently. Neither pytesseract.tesseract_cmd nor os.environ is local.
    token = _TESSERACT_REQUEST.set((directory, command, cancel_check))
    try:
        yield
    finally:
        _TESSERACT_REQUEST.reset(token)


def _tesseract_subprocess_env():
    env = platform_support.system_subprocess_env()
    directory, _, _ = _TESSERACT_REQUEST.get()
    if isinstance(directory, str) and directory:
        env["TESSDATA_PREFIX"] = directory
    return env


class _TesseractProcess:
    """Keep pytesseract's file/output handling while making its wait interruptible."""

    def __init__(self, process, cancel_check):
        self._process = process
        self._cancel_check = cancel_check

    def __getattr__(self, name):
        return getattr(self._process, name)

    def communicate(self, timeout=None):
        from component_runtime import communicate_cancellable
        from native_worker_client import check_cancel
        return communicate_cancellable(self._process, timeout=timeout or 60,
                                       check_cancel=lambda: check_cancel(self._cancel_check))


class _TesseractSystemSubprocess:
    """Keep pytesseract's direct probes out of the frozen application's runtime."""

    _clickntranslate_system_env = True
    _process_calls = {"Popen", "run", "call", "check_call", "check_output"}

    def __init__(self, original):
        self._original = original

    def __getattr__(self, name):
        original = getattr(self._original, name)
        if name not in self._process_calls:
            return original

        @functools.wraps(original)
        def system_process(*args, **kwargs):
            kwargs["env"] = _tesseract_subprocess_env()
            _, command, cancel_check = _TESSERACT_REQUEST.get()
            if command and args and isinstance(args[0], (list, tuple)):
                args = ([command, *args[0][1:]], *args[1:])
                if cancel_check is not None:
                    from native_worker_client import check_cancel
                    check_cancel(cancel_check)
                    if name == 'Popen':
                        return _TesseractProcess(original(*args, **kwargs), cancel_check)
                    if name == 'check_output':
                        # The first positioned read probes --version before OCR.
                        from component_runtime import run_cancellable
                        kwargs.setdefault('timeout', 10)
                        kwargs.setdefault('creationflags', getattr(self._original, 'CREATE_NO_WINDOW', 0))
                        result = run_cancellable(*args, **kwargs, check_cancel=lambda: check_cancel(cancel_check))
                        result.check_returncode()
                        return result.stdout
            return original(*args, **kwargs)

        return system_process


def _configure_pytesseract_system_environment(pytesseract):
    """Isolate system libraries and each job's language data for pytesseract."""
    module = pytesseract.pytesseract
    # get_tesseract_version() and get_languages() bypass subprocess_args in
    # pytesseract 0.3.13. Adapt only this library's subprocess reference so those
    # probes use the same clean environment as OCR, preserving their own cache
    # and parsing behavior. Bundled workers and os.environ are untouched.
    process_module = getattr(module, "subprocess", None)
    if process_module is not None and getattr(process_module, "_clickntranslate_system_env", False) is not True:
        module.subprocess = _TesseractSystemSubprocess(process_module)
    original = getattr(module, "subprocess_args", None)
    if not callable(original) or getattr(original, "_clickntranslate_system_env", False) is True:
        return

    def subprocess_args(*args, **kwargs):
        result = original(*args, **kwargs)
        result["env"] = _tesseract_subprocess_env()
        return result

    subprocess_args._clickntranslate_system_env = True
    module.subprocess_args = subprocess_args


def _system_tesseract_positions(pytesseract, image, language, **options):
    try:
        data = pytesseract.image_to_data(image, lang=language, output_type=pytesseract.Output.DICT, **options)
    except SystemExit as exc:
        # pytesseract 0.3.13 exits on unsupported --version output. Keep the
        # failure inside this request rather than unwinding the Qt worker.
        raise RuntimeError("Unsupported Tesseract version") from exc
    if not data:
        return {'text': []}  # Header only, no recognized words.
    if 'text' not in data and 'text\r' in data:
        # pytesseract splits on LF, leaving CR in the last field of each row.
        data['text'] = [word.rstrip('\r') for word in data.pop('text\r')]
    return data


def _run_tesseract_ocr_image_with_cmd(pil_image, tess_cmd, tess_lang, context, session_id,
                                      cancel_check=None, join_paragraphs=False, *, data_dir=None,
                                      single_word=False, page_six=None, psm_pages=None):
    from component_runtime import tesseract_lease
    with tesseract_lease(tess_cmd), _tesseract_model_scope(data_dir, tess_cmd, cancel_check):
        return _run_tesseract_ocr_image_leased(pil_image, tess_cmd, tess_lang, context, session_id,
                                             cancel_check, join_paragraphs, single_word=single_word,
                                             page_six=page_six, psm_pages=psm_pages)


def _run_tesseract_ocr_image_leased(pil_image, tess_cmd, tess_lang, context, session_id,
                                   cancel_check=None, join_paragraphs=False, *, single_word=False,
                                   page_six=None, psm_pages=None):
    from component_runtime import tesseract_generation, recognize_tesseract, tesseract_row_options
    generation = tesseract_generation(tess_cmd)
    options = {'cancel_check': cancel_check} if cancel_check is not None else {}
    if not generation:
        import pytesseract
        _configure_pytesseract_system_environment(pytesseract)

    if pil_image is None:
        return ""
    height = getattr(pil_image, "height", 0)
    width = getattr(pil_image, "width", 0)
    if height <= 0 or width <= 0:
        logging.warning(f"[OCR:{session_id}] Tesseract skipped for empty image in {context}")
        return ""

    best_text = ""
    best_score = float("-inf")
    for psm in ((8,) if single_word else _tesseract_psm_order(width, height)):
        if cancel_check and cancel_check():
            logging.info(f"[OCR:{session_id}] Tesseract interrupted before psm={psm}; context={context}")
            return ""
        tess_config = " ".join((f"--oem 3 --psm {psm}", *tesseract_row_options(tess_lang)))
        try:
            started = time.perf_counter()
            if join_paragraphs:
                from ocr_paragraphs import tesseract_items
                if psm_pages is not None and psm in psm_pages:
                    data = psm_pages[psm]
                elif psm == 6 and page_six is not None:
                    data = page_six
                elif generation:
                    data = recognize_tesseract(pil_image, tess_cmd, generation[1] / 'runtime/tessdata',
                                               tess_lang, psm, positions=True, **options)
                else:
                    data = _system_tesseract_positions(pytesseract, pil_image, tess_lang, config=tess_config)
                text = ocr_text_from_items(tesseract_items(data), join_paragraphs=True)
                if psm_pages is not None:
                    psm_pages[psm] = data
            else:
                text = (recognize_tesseract(pil_image, tess_cmd, generation[1] / 'runtime/tessdata', tess_lang, psm, **options)
                        if generation else pytesseract.image_to_string(pil_image, lang=tess_lang, config=tess_config))
            if cancel_check and cancel_check():
                return ""
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            stripped = text.strip()
            score = _score_recognized_text(stripped)
            logging.info(
                f"[OCR:{session_id}] Tesseract {context}; lang={tess_lang}, psm={psm}, "
                f"elapsed_ms={elapsed_ms:.1f}, raw_len={len(text)}, stripped_len={len(stripped)}, "
                f"score={score:.1f}, preview={_text_preview(stripped)}"
            )
            if stripped and score > best_score:
                best_text = text
                best_score = score
        except Exception as e:
            if cancel_check and cancel_check():
                return ""
            _log_ocr_exception(f"[OCR:{session_id}] Tesseract {context} failed with psm={psm}", e)
    if best_text:
        logging.info(
            f"[OCR:{session_id}] Tesseract {context} selected best result; "
            f"score={best_score:.1f}, preview={_text_preview(best_text.strip())}"
        )
    return best_text

def _tesseract_word_pages(variants, command, directory, cancel):
    """Reuse just mode 6. The ordinary pass and tie-breaking order stays intact."""
    if len(variants) != 3 or (cancel and cancel()):
        return None
    try:
        from component_runtime import tesseract_generation, tesseract_lease, recognize_tesseract_batch
        if not tesseract_generation(command):
            return None
        with tesseract_lease(command), _tesseract_model_scope(directory, command, cancel):
            pages = recognize_tesseract_batch(
                [image for _, image in variants], command, directory, 'ara', 6, cancel_check=cancel)
            return pages if len(pages) == len(variants) else None
    except Exception as exc:
        logging.debug("Tesseract will use separate reads (%s)", type(exc).__name__)
        return None


def _batch_area_enabled(mode, diagnostics, language, image):
    """Reuse the managed CLI across variants without changing the OCR hypotheses."""
    if (sys.platform != "win32" or mode != "translate" or diagnostics or
            os.environ.get("CLICKNTRANSLATE_OCR_BANDS", "") or
            _SCREEN_READER or _ARABIC_SCREEN_CHECK or
            os.environ.get("CLICKNTRANSLATE_ARABIC_PIXEL_CHECK") == "1"):
        return False
    if not (0 < image.width <= 800 and 0 < image.height <= 220):
        return False
    from ocr_line_mode import SUPPORTED
    return language in SUPPORTED


def _tesseract_screen_pages(variants, command, directory, cancel, screen_line,
                             *, language='ara', features=None):
    """Batch shared modes while keeping the ordinary per-variant scoring order."""
    if not variants or (cancel and cancel()):
        return None, None, None
    try:
        from component_runtime import tesseract_generation, tesseract_lease, recognize_tesseract_batch
        if not tesseract_generation(command):
            return None, None, None
        groups = {}
        pages = [{} for _ in variants]
        for index, (_, image) in enumerate(variants):
            for psm in _tesseract_psm_order(image.width, image.height):
                groups.setdefault(psm, []).append(index)
        line_page = None
        with tesseract_lease(command), _tesseract_model_scope(directory, command, cancel):
            if (language in ('eng', 'rus') and screen_line is None and features is None
                    and (_smart_ocr_enabled() or os.environ.get('CLICKNTRANSLATE_TESSERACT_GROUPED') == '1')):
                try:
                    from smart_ocr_tesseract import grouped
                    combined = grouped(variants, command, directory, language, _tesseract_psm_order, cancel)
                    if combined is not None:
                        return combined, None, None
                except Exception as error:
                    logging.debug("Using ordinary Tesseract batches (%s)", type(error).__name__)
            for psm in sorted(groups):
                if cancel and cancel():
                    return None, None, None
                indices = groups[psm]
                images = [variants[i][1] for i in indices]
                extra = psm == 6 and screen_line is not None
                if extra:
                    images.append(screen_line)
                probe = psm == 6 and features is not None
                if probe:
                    from screen_reader import tess_views
                    images.extend(tess_views(features))
                if len(images) < 2:
                    continue  # The ordinary pass will collect this individual result.
                data = recognize_tesseract_batch(images, command, directory, language, psm, cancel_check=cancel)
                if len(data) != len(images) or not all(isinstance(d, dict) and 'text' in d for d in data):
                    raise ValueError('incomplete Tesseract batch')
                for i, page in zip(indices, data):
                    pages[i][psm] = page
                if extra:
                    line_page = data[len(indices)]
                if probe:
                    from screen_reader import TESS_LANG, tess_consensus
                    fast = tess_consensus(data[:len(indices)] + data[-2:], TESS_LANG[language], features)
                    if fast:
                        return None, None, fast
        return pages, line_page, None
    except Exception as exc:
        logging.debug("Tesseract will use separate reads (%s)", type(exc).__name__)
        return None, None, None


def _recognize_tesseract_variants_with_cmd(
    pil_variants,
    tess_cmd,
    tess_lang,
    context,
    session_id,
    status_callback=None,
    cancel_check=None,
    join_paragraphs=False,
    *, batch_word=False, screen_line=None, screen_worker=None, batch_area=False,
):
    if cancel_check and cancel_check():
        return ""
    if not tess_cmd:
        logging.error(f"[OCR:{session_id}] Tesseract executable not found for {context}.")
        return None

    logging.info(f"[OCR:{session_id}] Using Tesseract at: {tess_cmd}; context={context}, lang={tess_lang}")
    data_dir = _configure_installed_tesseract_data(tess_cmd, tess_lang)
    if not data_dir:
        logging.error(
            f"[OCR:{session_id}] Tesseract language data is not installed for {tess_lang}; "
            "use Settings > Language packages."
        )
        return ""
    if cancel_check and cancel_check():
        return ""

    best_text = ""
    best_score = float("-inf")
    best_label = ""
    pages = None
    grouped = line_page = None
    if screen_worker is not None or (batch_word and join_paragraphs and tess_lang == 'ara' and _ARABIC_SCREEN_CHECK):
        grouped, line_page, fast = _tesseract_screen_pages(
            pil_variants, tess_cmd, data_dir, cancel_check, screen_line,
            language=tess_lang, features=getattr(screen_worker, 'line_features', None))
        if fast and not (cancel_check and cancel_check()):
            screen_worker.screen_route = 'line'
            return fast
    elif batch_area and join_paragraphs and context == 'primary':
        # Reuse the same TSV pages and the same scoring order. A bad or
        # missing page makes the batch helper yield to separate calls.
        grouped, _, _ = _tesseract_screen_pages(
            pil_variants, tess_cmd, data_dir, cancel_check, None, language=tess_lang)
    elif batch_word and join_paragraphs and tess_lang == 'ara':
        pages = _tesseract_word_pages(pil_variants, tess_cmd, data_dir, cancel_check)
    for index, (label, pil_image) in enumerate(pil_variants or []):
        if cancel_check and cancel_check():
            logging.info(f"[OCR:{session_id}] Tesseract interrupted before variant={label}; context={context}")
            return ""
        text = _run_tesseract_ocr_image_with_cmd(
            pil_image,
            tess_cmd,
            tess_lang,
            f"{context}-{label}",
            session_id,
            cancel_check=cancel_check,
            join_paragraphs=join_paragraphs,
            data_dir=data_dir,
            **({"page_six": pages[index]} if pages is not None else {}),
            **({"psm_pages": grouped[index]} if grouped is not None else {}),
        )
        if cancel_check and cancel_check():
            return ""
        score = _score_recognized_text(text)
        logging.info(
            f"[OCR:{session_id}] Tesseract variant={label}; context={context}, "
            f"score={score:.1f}, len={len(text or '')}, preview={_text_preview(text)}"
        )
        if text and score > best_score:
            best_text = text
            best_score = score
            best_label = label

    if best_text:
        logging.info(
            f"[OCR:{session_id}] Tesseract selected variant={best_label}; "
            f"score={best_score:.1f}, preview={_text_preview(best_text)}"
        )
    if line_page is not None:
        if cancel_check and cancel_check():
            return ""
        try:
            from arabic_screen import choose_tesseract
            options = {(label, psm): data for (label, _), results in zip(pil_variants, grouped)
                       for psm, data in results.items()}
            selected = choose_tesseract(best_text, line_page, options)
            if isinstance(selected, str) and selected.strip():
                best_text = selected
        except Exception as exc:
            logging.debug("Tesseract screen check unavailable (%s)", type(exc).__name__)
        if cancel_check and cancel_check():
            return ""
    return best_text


_RAPID_OCR_ENGINE = None
_RAPID_OCR_IMPORT_ERROR = None
_RAPID_OCR_LOCAL_PATHS_READY = False
_RAPID_OCR_DLL_DIR_HANDLES = []
_NATIVE_OCR_RUNTIME_LOCK = threading.RLock()


def _serialized_native_ocr_runtime(function):
    """Keep native OCR imports and cache resets out of concurrent threads.

    Torch/ONNX Runtime load process-wide DLLs on Windows.  Two language-manager
    windows used to be able to probe those modules at the same time, which can
    hang the UI and may even terminate Python inside the native loader.
    """
    @functools.wraps(function)
    def locked(*args, **kwargs):
        with _NATIVE_OCR_RUNTIME_LOCK:
            return function(*args, **kwargs)

    return locked


def _native_ocr_worker_enabled():
    from component_runtime import managed_runtime
    if managed_runtime() or managed_runtime('easyocr'):
        return True
    if getattr(sys, "frozen", False):
        return bool(_native_ocr_worker_path())
    # Re-importing Torch after removing/reinstalling an engine can fail in its
    # native NumPy bridge. Source launches need the same process isolation as
    # the frozen Mac application, including installer validation.
    return bool(platform_support.IS_MAC or getattr(sys, "frozen", False)
                or os.environ.get("CLICKNTRANSLATE_USE_OCR_WORKER") == "1")


def _native_ocr_worker_path():
    if not getattr(sys, "frozen", False):
        return ""
    executable_dir = os.path.dirname(sys.executable)
    worker_name = platform_support.executable_name("OcrWorker")
    for path in (
        os.path.join(executable_dir, "_internal", worker_name),
        os.path.join(executable_dir, worker_name),
    ):
        if os.path.isfile(path):
            return path
    return ""


def _native_ocr_worker_command():
    if getattr(sys, "frozen", False):
        worker_path = _native_ocr_worker_path()
        return [worker_path] if os.path.isfile(worker_path) else []
    worker_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocr_worker.py")
    return [sys.executable, worker_script] if os.path.isfile(worker_script) else []


def _call_native_ocr_worker(request, pil_variants=None, timeout=1800, *, cancel_check=None,
                            resident_only=False, reuse_only=False):
    from contextlib import nullcontext
    from component_runtime import managed_runtime, worker_environment, source_ocr_adapter_command
    from component_catalog import component_store_path
    from component_store import ComponentStore
    from native_worker_client import OCR_CLIENT, check_cancel, WorkerBusy
    check_cancel(cancel_check)
    runtime = managed_runtime(request.get('engine'))
    smart_line = bool(request.get('smart_line'))
    if smart_line:
        expected = str(runtime['folder']) if runtime else _rapidocr_unmanaged_root()
        if (request.get('root_dir') != expected or request.get('component_models_only') is not bool(runtime)
                or request.get('allow_download') is not False):
            raise RuntimeError('The local OCR generation changed during recognition.')
    current_adapter = source_ocr_adapter_command(runtime) if runtime else None
    if (runtime and not current_adapter and _smart_ocr_enabled() and getattr(sys, 'frozen', False)
            and request.get('action') in ('prepare', 'recognize') and request.get('engine') == 'rapidocr'
            and request.get('language_code') in ('en', 'ru', 'ar') and not request.get('band_version')
            and not os.environ.get('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR')):
        from component_runtime import smart_ocr_adapter_command
        from rapidocr_models import LANGUAGE_MODELS, asset_path, model_roots
        keys = ('det', 'cls', LANGUAGE_MODELS[request['language_code']])
        roots = model_roots(str(runtime['folder']), managed=True)
        if all(asset_path(k, roots) for k in keys):
            current_adapter = smart_ocr_adapter_command(runtime)
    if (runtime and not current_adapter and
            (request.get('band_version') or smart_line or (reuse_only and request.get('arabic_word')))):
        raise RuntimeError('The installed OCR adapter cannot accept line crops.')
    command = (current_adapter or runtime['command']) if runtime else _native_ocr_worker_command()
    if not command:
        raise RuntimeError("Native OCR worker is missing from this build.")

    temp_dir = tempfile.mkdtemp(prefix="clickntranslate_ocr_")
    try:
        images = []
        for index, (label, image) in enumerate(pil_variants or []):
            check_cancel(cancel_check)
            image_path = os.path.join(temp_dir, f"image-{index + 1}.png")
            if (_SCREEN_READER or request.get("band_version") or _smart_ocr_enabled()) and request.get("engine") == "rapidocr":
                image.save(image_path, format="PNG", compress_level=1)
            else:
                image.save(image_path, format="PNG")
            images.append({"label": str(label), "path": image_path})
        payload = dict(request)
        # Ask our own worker to respect an already restricted Windows CPU set.
        # Neither the process affinity nor the legacy benchmark flags change.
        if (sys.platform == 'win32' and request.get('engine') == 'rapidocr'
                and (runtime is None or current_adapter) and _smart_ocr_enabled()
                and request.get('language_code') in ('en', 'ru', 'ar')):
            payload['respect_affinity'] = True
        preview = _BAND_READER and request.get('engine') == 'rapidocr'
        if smart_line and not runtime:
            payload['bundled_line'] = True
        if runtime:
            if current_adapter and (preview or getattr(sys, 'frozen', False)):
                payload['component_models_only'] = True
            elif (_smart_ocr_enabled() and current_adapter and request.get('engine') == 'rapidocr'
                  and request.get('language_code') in ('en', 'ru')
                  and not os.environ.get('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR')):
                # Reuse the same resident model across a line attempt and a
                # normal read, only if the full set is installed in this bundle.
                from rapidocr_models import LANGUAGE_MODELS, asset_path, model_roots
                roots = model_roots(str(runtime['folder']), managed=True)
                keys = ('det', 'cls', LANGUAGE_MODELS[request['language_code']])
                if all(asset_path(k, roots) for k in keys):
                    payload['component_models_only'] = True
            payload['root_dir'] = str(runtime['folder'])
            payload['work_dir'] = temp_dir
            payload['allow_download'] = False
        elif preview and request.get('action') == 'prepare':
            # The selected generation may have been removed since inventory.
            payload['root_dir'] = _rapidocr_unmanaged_root()
        payload["images"] = images
        request_path = os.path.join(temp_dir, "request.json")
        with open(request_path, "w", encoding="utf-8") as request_file:
            json.dump(payload, request_file, ensure_ascii=False)

        startupinfo = None
        creationflags = 0
        if sys.platform == "win32":
            creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        store = ComponentStore(component_store_path()) if runtime else None
        generation = runtime['receipt']['generation'] if runtime else None
        lease = store.lease(generation) if runtime else nullcontext()
        # The installed adapter is immutable/verified. Do not try the new
        # protocol against older component releases or start a probe process.
        persistent = ((platform_support.IS_WINDOWS or runtime is not None)
                      and (payload.get('action') == 'prepare'
                           or (payload.get('action') == 'recognize' and bool(images)))
                      and not payload.get('allow_download'))
        if runtime and persistent and not current_adapter:
            try:
                marker = os.path.join(str(runtime['folder']), 'runtime', 'COMPONENT.json')
                with open(marker, encoding='utf-8') as source:
                    persistent = json.load(source).get('ocr_worker_protocol') == 2
            except (OSError, ValueError):
                persistent = False

        def child_environment(*, resident):
            # Preserve the normal launch contract. Only a local preview can
            # inherit its model override, including after a busy-worker retry.
            local = runtime is None and (preview or not resident)
            env = worker_environment(managed=False) if local else worker_environment()
            if preview and runtime and not current_adapter:
                env.pop('CLICKNTRANSLATE_OCR_BANDS', None)
            return env

        with lease:
            if persistent:
                environment = child_environment(resident=True)
                if runtime:
                    environment['CLICKNTRANSLATE_OCR_LEASE'] = str(store.root / 'leases' / (generation + '.lock'))
                identity = (tuple(command), generation, payload.get('engine'), payload.get('root_dir'),
                            payload.get('language_code'), tuple(payload.get('language_codes') or []))
                if preview and runtime is None:
                    identity += (environment.get('CLICKNTRANSLATE_RAPIDOCR_MODEL_DIR'),)
                from worker_lease import WorkerIsolationUnavailable
                def retire_generation():
                    if store is not None and (store.root / 'gc-pending').exists():
                        from component_store import _schedule_collection
                        _schedule_collection(store.root)
                try:
                    response = OCR_CLIENT.request(command, identity, request_path, environment=environment,
                                                  timeout=timeout, cancel=cancel_check,
                                                  fallback_for_other_model=True,
                                                  engine=payload.get('engine'),
                                                  prepare_only=payload.get('action') == 'prepare',
                                                  background=payload.get('action') == 'prepare',
                                                  on_exit=retire_generation,
                                                  **({'reuse_only': True} if reuse_only else {}))
                except (WorkerIsolationUnavailable, WorkerBusy):
                    # Restricted Windows job hosts retain the established
                    # one-shot process contract, without weakening ownership.
                    pass
                else:
                    if response.get('error'):
                        raise RuntimeError(str(response['error']))
                    return response
            if reuse_only or smart_line:
                raise WorkerBusy('Optional reader cannot reuse a resident model')
            if resident_only:
                # A one-shot warmup would immediately discard the model and
                # waste CPU. Older immutable adapters keep normal OCR behavior.
                return {'prepared': False, 'available': False, 'error': ''}
            runner = subprocess.run
            options = {}
            if cancel_check is not None:
                from component_runtime import run_cancellable
                runner = run_cancellable
                options['check_cancel'] = lambda: check_cancel(cancel_check)
            command, environment = platform_support.owned_worker_command(
                command, child_environment(resident=False))
            completed = runner(
                [*command, request_path],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                startupinfo=startupinfo,
                creationflags=creationflags,
                env=environment,
                **options,
            )
        output = (completed.stdout or "").strip()
        if completed.returncode != 0:
            detail = (completed.stderr or output or f"exit code {completed.returncode}").strip()
            raise RuntimeError(f"Native OCR worker failed: {detail[:1200]}")
        try:
            response = json.loads(output)
        except Exception as exc:
            detail = (completed.stderr or output or "empty output").strip()
            raise RuntimeError(f"Native OCR worker returned invalid output: {detail[:1200]}") from exc
        if response.get("error"):
            raise RuntimeError(str(response["error"]))
        return response
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _rapidocr_model_inventory():
    from component_runtime import managed_runtime
    from rapidocr_models import installed_languages
    runtime = managed_runtime('rapidocr')
    root = str(runtime['folder']) if runtime else _rapidocr_unmanaged_root()
    if _BAND_READER and runtime:
        # The private interpreter cannot borrow a package from the host.
        paths = _rapidocr_local_candidate_paths(root)
        if not _python_package_file_present(paths, ('rapidocr',)):
            legacy = _python_package_file_present(paths, ('rapidocr_onnxruntime',))
            return root, runtime, ['en', 'zh'] if legacy else []
    languages = (installed_languages(root, runtime=runtime) if _BAND_READER
                 else installed_languages(root))
    return root, runtime, languages


def prepare_selected_ocr(engine, language, *, cancel_check=None):
    """Prepare only a selected, installed resident model, without screen I/O."""
    if str(engine).lower() != 'rapidocr':
        return False
    from worker_lease import memory_pressure_high
    from native_worker_client import check_cancel
    check_cancel(cancel_check)
    if memory_pressure_high():
        return False
    root, runtime, languages = _rapidocr_model_inventory()
    if _BAND_READER and not runtime and not _python_package_file_present(
        _rapidocr_local_candidate_paths(root) + list(sys.path), ('rapidocr',)
    ):
        return False
    language = str(language or 'en').lower().replace('_', '-').split('-')[0]
    if language not in languages:
        return False
    response = _call_native_ocr_worker(
        {'action': 'prepare', 'engine': 'rapidocr',
         'root_dir': root,
         'language_code': language, 'allow_download': False},
        cancel_check=cancel_check, resident_only=True)
    return bool(response.get('prepared'))


def _probe_native_ocr_worker(
    engine,
    root_dir,
    language_codes=None,
    initialize=False,
    allow_download=False,
):
    request = {
        "action": "recognize" if initialize else "import",
        "engine": engine,
        "root_dir": root_dir,
        "language_codes": list(language_codes or []),
        "allow_download": bool(allow_download),
    }
    try:
        _call_native_ocr_worker(request)
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _recognize_with_native_ocr_worker(
    engine,
    pil_variants,
    context,
    session_id,
    language_code="en",
    status_callback=None,
    join_paragraphs=False,
    cancel_check=None,
    review_boxes=False,
):
    if status_callback:
        engine_name = "RapidOCR" if engine == "rapidocr" else "EasyOCR" if engine == "easyocr" else engine
        status_callback(f"Starting {engine_name}…")
    if engine == 'rapidocr':
        root_dir = _rapidocr_unmanaged_root() if _BAND_READER else _rapidocr_local_root()
    else:
        root_dir = _easyocr_local_root()
    language_codes = easyocr_language_codes(language_code) if engine == "easyocr" else []
    response = _call_native_ocr_worker(
        {
            "action": "recognize",
            "engine": engine,
            "root_dir": root_dir,
            "language_codes": language_codes,
            "language_code": language_code,
            **({"compact_page": True} if (_SCREEN_READER and join_paragraphs and context == "primary"
                                 and engine == "rapidocr" and language_code in ("ja", "zh")
                                 and pil_variants and pil_variants[0][1].height <= 130
                                 and pil_variants[0][1].width <= 1300) else {}),
            # Recognition must never trigger a model download. Optional OCR
            # packages are prepared explicitly from Settings > Language packages.
            "allow_download": False,
        },
        pil_variants=pil_variants,
        cancel_check=cancel_check,
    )

    auto_candidates = []
    best_reason = f"{engine}_empty"
    for result in response.get("results") or []:
        if result.get("error"):
            best_reason = f"{engine}_error"
            logging.error(
                f"[OCR:{session_id}] {engine} worker variant={result.get('label')}; "
                f"context={context} failed: {result['error']}"
            )
            continue
        text = str(result.get("text") or "").strip()
        if join_paragraphs:
            from ocr_paragraphs import merge_text_lines
            text = (ocr_text_from_items(result['items'], join_paragraphs=True)
                    if result.get('items') else merge_text_lines(text))
        confidence = float(result.get("confidence") or 0.0)
        confidence_floor = 0.20 if engine == "easyocr" else 0.28
        reject_reason = (
            f"low_{engine}_confidence"
            if text and confidence and confidence < confidence_floor
            else ""
        )
        candidate = _make_auto_ocr_candidate(
            text,
            engine=engine,
            language_code=language_code if engine == "easyocr" else "",
            image_label=str(result.get("label") or ""),
            confidence=confidence,
            boxes_count=int(result.get("boxes_count") or 0),
            elapsed_ms=float(result.get("elapsed_ms") or 0.0),
            reject_reason=reject_reason,
        )
        auto_candidates.append(candidate)
        if candidate.reject_reason:
            best_reason = candidate.reject_reason

    selected, selector_reason = _select_best_auto_ocr_candidate(
        auto_candidates,
        session_id=session_id,
        context=f"{engine} OCR worker",
    )
    if selected is not None:
        text = selected.text
        if (review_boxes and _smart_ocr_enabled() and engine == "rapidocr" and context == "primary"
                and language_code == "ar" and join_paragraphs and 0 < len(text) <= 120
                and cancel_check and not cancel_check()):
            try:
                from smart_ocr_real import inspect_real
                # Worker coordinates refer to the padded raw variant, not the
                # original capture. Never reuse coordinates across requests.
                raw = next((im for label, im in pil_variants if label == "raw"), None)
                checked = inspect_real(response.get("results"), text, cancel_check, image=raw)
                if (checked and checked != text and not cancel_check()
                        and [c for c in checked if c.isdecimal()] == [c for c in text if c.isdecimal()]):
                    text = checked
            except Exception as exc:
                logging.debug("Arabic geometry check unavailable (%s)", type(exc).__name__)
        return text, ""
    return "", selector_reason or best_reason


def _rapidocr_local_root():
    from component_runtime import managed_runtime
    runtime = managed_runtime()
    return str(runtime['folder']) if runtime else _rapidocr_unmanaged_root()


def _rapidocr_unmanaged_root():
    return (
        os.environ.get("CLICKNTRANSLATE_RAPIDOCR_DIR")
        or os.path.join(get_portable_dir(), "ocr", "rapidocr")
    )


def _rapidocr_local_candidate_paths(root_dir=None):
    root_dir = root_dir or _rapidocr_local_root()
    candidates = [
        root_dir,
        os.path.join(root_dir, 'runtime/python/lib/python3.12/site-packages'),
        os.path.join(root_dir, 'runtime', 'site-packages'),
        os.path.join(root_dir, "site-packages"),
        os.path.join(root_dir, "Lib", "site-packages"),
        os.path.join(root_dir, "lib", "site-packages"),
    ]
    try:
        for name in os.listdir(root_dir):
            lower = name.lower()
            if lower.startswith("python") or lower in {"venv", ".venv"}:
                candidates.append(os.path.join(root_dir, name, "Lib", "site-packages"))
                candidates.append(os.path.join(root_dir, name, "lib", "site-packages"))
    except Exception:
        pass

    unique = []
    seen = set()
    for path in candidates:
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized in seen or not os.path.isdir(path):
            continue
        seen.add(normalized)
        unique.append(os.path.abspath(path))
    return unique


def _rapidocr_dll_candidate_paths(package_paths):
    candidates = []
    for path in package_paths:
        candidates.append(path)
        candidates.append(os.path.join(path, "onnxruntime", "capi"))
        candidates.append(os.path.join(path, "cv2"))
    unique = []
    seen = set()
    for path in candidates:
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized in seen or not os.path.isdir(path):
            continue
        seen.add(normalized)
        unique.append(os.path.abspath(path))
    return unique


def _ensure_rapidocr_local_paths():
    global _RAPID_OCR_LOCAL_PATHS_READY
    if _RAPID_OCR_LOCAL_PATHS_READY:
        return
    package_paths = _rapidocr_local_candidate_paths()
    for path in reversed(package_paths):
        if path not in sys.path:
            sys.path.insert(0, path)
            logging.info(f"RapidOCR local path added: {path}")
    if hasattr(os, "add_dll_directory"):
        for path in _rapidocr_dll_candidate_paths(package_paths):
            try:
                _RAPID_OCR_DLL_DIR_HANDLES.append(os.add_dll_directory(path))
            except Exception as exc:
                logging.debug(f"RapidOCR DLL path skipped {path}: {exc}")
    _RAPID_OCR_LOCAL_PATHS_READY = True


@_serialized_native_ocr_runtime
def reset_rapidocr_runtime_cache(clear_modules=False):
    global _RAPID_OCR_ENGINE, _RAPID_OCR_IMPORT_ERROR, _RAPID_OCR_LOCAL_PATHS_READY
    from ocr_readiness import invalidate
    invalidate('rapidocr')
    _RAPID_OCR_ENGINE = None
    _RAPID_OCR_IMPORT_ERROR = None
    _RAPID_OCR_LOCAL_PATHS_READY = False
    while _RAPID_OCR_DLL_DIR_HANDLES:
        handle = _RAPID_OCR_DLL_DIR_HANDLES.pop()
        try:
            handle.close()
        except Exception:
            pass
    if clear_modules:
        prefixes = ("rapidocr", "rapidocr_onnxruntime", "onnxruntime", "cv2")
        for module_name in list(sys.modules):
            if module_name in prefixes or any(module_name.startswith(prefix + ".") for prefix in prefixes):
                sys.modules.pop(module_name, None)


def _isolated_rapidocr_enabled():
    # A cold ONNX Runtime import in a Windows Qt process can terminate the
    # interpreter before Python can recover. Use our existing, lazy worker
    # for source runs too. Other readers retain their own dispatch policy.
    if platform_support.IS_WINDOWS and not getattr(sys, 'frozen', False):
        return True
    return _native_ocr_worker_enabled()


@_serialized_native_ocr_runtime
def rapidocr_importable():
    global _RAPID_OCR_IMPORT_ERROR
    if _isolated_rapidocr_enabled():
        available, error = _probe_native_ocr_worker("rapidocr", _rapidocr_local_root())
        _RAPID_OCR_IMPORT_ERROR = None if available else error
        return available, error
    _ensure_rapidocr_local_paths()
    errors = []
    try:
        from rapidocr import RapidOCR  # noqa: F401
        _RAPID_OCR_IMPORT_ERROR = None
        return True, ""
    except Exception as exc:
        errors.append(f"rapidocr: {exc}")
        try:
            from rapidocr_onnxruntime import RapidOCR  # noqa: F401
            _RAPID_OCR_IMPORT_ERROR = None
            return True, ""
        except Exception as legacy_exc:
            errors.append(f"rapidocr_onnxruntime: {legacy_exc}")
    _RAPID_OCR_IMPORT_ERROR = "; ".join(errors)
    return False, _RAPID_OCR_IMPORT_ERROR


@_serialized_native_ocr_runtime
def _get_rapidocr_engine(language_code='en'):
    global _RAPID_OCR_ENGINE, _RAPID_OCR_IMPORT_ERROR, _RAPID_OCR_ENGINE_LANGUAGE
    if _RAPID_OCR_ENGINE is not None and globals().get('_RAPID_OCR_ENGINE_LANGUAGE') == language_code:
        return _RAPID_OCR_ENGINE

    _ensure_rapidocr_local_paths()
    rapid_cls = None
    errors = []
    try:
        from rapidocr import RapidOCR as rapid_cls
    except Exception as exc:
        errors.append(f"rapidocr: {exc}")
        try:
            from rapidocr_onnxruntime import RapidOCR as rapid_cls
        except Exception as legacy_exc:
            errors.append(f"rapidocr_onnxruntime: {legacy_exc}")

    if rapid_cls is None:
        _RAPID_OCR_IMPORT_ERROR = "; ".join(errors)
        logging.error(f"RapidOCR is not available: {_RAPID_OCR_IMPORT_ERROR}")
        return None

    try:
        from rapidocr_models import create_engine
        _RAPID_OCR_ENGINE = create_engine(rapid_cls, language_code, _rapidocr_local_root())
        _RAPID_OCR_ENGINE_LANGUAGE = language_code
        _RAPID_OCR_IMPORT_ERROR = None
        return _RAPID_OCR_ENGINE
    except Exception as exc:
        _RAPID_OCR_IMPORT_ERROR = str(exc)
        logging.exception('RapidOCR initialization failed for %s', language_code)
        return None


def rapidocr_available():
    if _isolated_rapidocr_enabled():
        available, _error = _probe_native_ocr_worker(
            "rapidocr", _rapidocr_local_root(), initialize=True
        )
        return available
    return _get_rapidocr_engine() is not None


def rapidocr_status():
    # A package/status page is not a recognition request. Inspect installed
    # assets here; explicit installation validation and actual OCR load models.
    root, managed, languages = _rapidocr_model_inventory()
    available = bool(languages)
    if available and not managed and not _native_ocr_worker_path():
        from importlib.machinery import PathFinder
        paths = [*sys.path, *_rapidocr_local_candidate_paths(root)]
        available = any(PathFinder.find_spec(name, paths) is not None
                        for name in ('rapidocr', 'rapidocr_onnxruntime'))
    return available, "" if available else "RapidOCR runtime or models are not installed"


def _recognize_rapidocr_variants(pil_variants, context, session_id, cancel_check=None,
                                 join_paragraphs=False, language_code='en', review_boxes=False):
    if _isolated_rapidocr_enabled():
        try:
            return _recognize_with_native_ocr_worker(
                "rapidocr", pil_variants, context, session_id,
                **({"review_boxes": True} if review_boxes else {}),
                join_paragraphs=join_paragraphs,
                language_code=language_code,
                cancel_check=cancel_check,
            )
        except Exception as exc:
            _log_ocr_exception(f"[OCR:{session_id}] RapidOCR worker failed", exc)
            return "", "rapidocr_unavailable"
    engine = _get_rapidocr_engine(language_code)
    if engine is None:
        return "", "rapidocr_unavailable"
    auto_candidates = []
    best_reason = "rapidocr_empty"

    for label, pil_image in pil_variants or []:
        if cancel_check and cancel_check():
            logging.info(f"[OCR:{session_id}] RapidOCR interrupted before variant={label}; context={context}")
            break
        try:
            image = pil_image.convert("RGB") if getattr(pil_image, "mode", "") != "RGB" else pil_image
            started = time.perf_counter()
            items = None
            if label == 'game' and context == 'game-continuous' and language_code == 'en':
                from game_counter import read_game_counter
                items = read_game_counter(engine, image)
            if items is None:
                output = engine(image)
                if cancel_check and cancel_check():
                    logging.info(f"[OCR:{session_id}] RapidOCR interrupted after variant={label}; context={context}")
                    break
                items = _parse_rapidocr_output(output, image=image, engine=engine, language_code=language_code)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            text = ocr_text_from_items(items, join_paragraphs=join_paragraphs)
            confidences = [item[2] for item in items if item[2] > 0]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
            reject_reason = ""
            if text and avg_confidence and avg_confidence < 0.28:
                reject_reason = "low_rapidocr_confidence"
            candidate = _make_auto_ocr_candidate(
                text,
                engine="rapidocr",
                image_label=label,
                confidence=avg_confidence,
                boxes_count=len(items),
                elapsed_ms=elapsed_ms,
                reject_reason=reject_reason,
            )
            auto_candidates.append(candidate)
            if candidate.reject_reason:
                best_reason = candidate.reject_reason
        except Exception as exc:
            best_reason = "rapidocr_error"
            _log_ocr_exception(f"[OCR:{session_id}] RapidOCR variant={label}; context={context} failed", exc)

    selected, selector_reason = _select_best_auto_ocr_candidate(
        auto_candidates,
        session_id=session_id,
        context=f"RapidOCR {context}",
    )
    if selected is not None:
        return selected.text, ""
    if selector_reason:
        best_reason = selector_reason
    return "", best_reason


_EASY_OCR_READERS = {}
_EASY_OCR_IMPORT_ERROR = None
_EASY_OCR_LOCAL_PATHS_READY = False
_EASY_OCR_DLL_DIR_HANDLES = []


def _easyocr_local_root():
    from component_runtime import managed_runtime
    runtime = managed_runtime('easyocr')
    if runtime:
        return str(runtime['folder'])
    return (
        os.environ.get("CLICKNTRANSLATE_EASYOCR_DIR")
        or os.path.join(get_portable_dir(), "ocr", "easyocr")
    )


def _easyocr_local_candidate_paths(root_dir=None):
    root_dir = root_dir or _easyocr_local_root()
    candidates = [
        root_dir,
        os.path.join(root_dir, 'runtime/python/lib/python3.12/site-packages'),
        os.path.join(root_dir, "site-packages"),
        os.path.join(root_dir, "Lib", "site-packages"),
        os.path.join(root_dir, "lib", "site-packages"),
    ]
    try:
        for name in os.listdir(root_dir):
            lower = name.lower()
            if lower.startswith("python") or lower in {"venv", ".venv"}:
                candidates.append(os.path.join(root_dir, name, "Lib", "site-packages"))
                candidates.append(os.path.join(root_dir, name, "lib", "site-packages"))
    except Exception:
        pass

    unique = []
    seen = set()
    for path in candidates:
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized in seen or not os.path.isdir(path):
            continue
        seen.add(normalized)
        unique.append(os.path.abspath(path))
    return unique


def _easyocr_dll_candidate_paths(package_paths):
    candidates = []
    for path in package_paths:
        candidates.append(path)
        candidates.append(os.path.join(path, "cv2"))
        candidates.append(os.path.join(path, "torch", "lib"))
        candidates.append(os.path.join(path, "torchvision"))
        candidates.append(os.path.join(path, "numpy.libs"))
    unique = []
    seen = set()
    for path in candidates:
        normalized = os.path.normcase(os.path.abspath(path))
        if normalized in seen or not os.path.isdir(path):
            continue
        seen.add(normalized)
        unique.append(os.path.abspath(path))
    return unique


def _ensure_easyocr_local_paths():
    global _EASY_OCR_LOCAL_PATHS_READY
    if _EASY_OCR_LOCAL_PATHS_READY:
        return
    package_paths = _easyocr_local_candidate_paths()
    for path in reversed(package_paths):
        if path not in sys.path:
            sys.path.insert(0, path)
            logging.info(f"EasyOCR local path added: {path}")
    if hasattr(os, "add_dll_directory"):
        for path in _easyocr_dll_candidate_paths(package_paths):
            try:
                _EASY_OCR_DLL_DIR_HANDLES.append(os.add_dll_directory(path))
            except Exception as exc:
                logging.debug(f"EasyOCR DLL path skipped {path}: {exc}")
    _EASY_OCR_LOCAL_PATHS_READY = True


@_serialized_native_ocr_runtime
def reset_easyocr_runtime_cache(clear_modules=False):
    global _EASY_OCR_READERS, _EASY_OCR_IMPORT_ERROR, _EASY_OCR_LOCAL_PATHS_READY
    from ocr_readiness import invalidate
    invalidate('easyocr')
    _EASY_OCR_READERS = {}
    _EASY_OCR_IMPORT_ERROR = None
    _EASY_OCR_LOCAL_PATHS_READY = False
    while _EASY_OCR_DLL_DIR_HANDLES:
        handle = _EASY_OCR_DLL_DIR_HANDLES.pop()
        try:
            handle.close()
        except Exception:
            pass
    if clear_modules:
        prefixes = (
            "easyocr",
            "torch",
            "torchvision",
            "cv2",
            "skimage",
            "scipy",
            "pyclipper",
            "shapely",
            "bidi",
            "yaml",
        )
        for module_name in list(sys.modules):
            if module_name in prefixes or any(module_name.startswith(prefix + ".") for prefix in prefixes):
                sys.modules.pop(module_name, None)


@_serialized_native_ocr_runtime
def easyocr_importable():
    global _EASY_OCR_IMPORT_ERROR
    from component_runtime import managed_runtime
    from component_easyocr import legacy_disabled
    if not managed_runtime('easyocr') and legacy_disabled():
        return False, 'EasyOCR is not installed'
    if _native_ocr_worker_enabled():
        available, error = _probe_native_ocr_worker("easyocr", _easyocr_local_root())
        _EASY_OCR_IMPORT_ERROR = None if available else error
        return available, error
    _ensure_easyocr_local_paths()
    try:
        import easyocr  # noqa: F401
        _EASY_OCR_IMPORT_ERROR = None
        return True, ""
    except Exception as exc:
        _EASY_OCR_IMPORT_ERROR = str(exc)
        return False, _EASY_OCR_IMPORT_ERROR


def _easyocr_model_dir():
    model_dir = os.path.join(_easyocr_local_root(), "models")
    os.makedirs(model_dir, exist_ok=True)
    return model_dir


@_serialized_native_ocr_runtime
def _get_easyocr_reader(language_code, download_enabled=False):
    global _EASY_OCR_IMPORT_ERROR
    language_codes = tuple(easyocr_language_codes(language_code))
    if language_codes in _EASY_OCR_READERS:
        return _EASY_OCR_READERS[language_codes]

    _ensure_easyocr_local_paths()
    try:
        import easyocr
        model_dir = _easyocr_model_dir()
        user_network_dir = os.path.join(_easyocr_local_root(), "user_network")
        os.makedirs(user_network_dir, exist_ok=True)
        reader = easyocr.Reader(
            list(language_codes),
            gpu=False,
            model_storage_directory=model_dir,
            user_network_directory=user_network_dir,
            download_enabled=bool(download_enabled),
            verbose=False,
        )
        _EASY_OCR_READERS[language_codes] = reader
        _EASY_OCR_IMPORT_ERROR = None
        logging.info(f"EasyOCR reader initialized for languages={language_codes}; model_dir={model_dir}")
        return reader
    except Exception as exc:
        _EASY_OCR_IMPORT_ERROR = str(exc)
        logging.exception(f"EasyOCR reader initialization failed for languages={language_codes}: {exc}")
        return None


def easyocr_available(language_code="en", download_enabled=False):
    global _EASY_OCR_IMPORT_ERROR
    from component_runtime import managed_runtime
    from component_easyocr import legacy_disabled
    if not managed_runtime('easyocr') and legacy_disabled():
        return False
    if _native_ocr_worker_enabled():
        available, error = _probe_native_ocr_worker(
            "easyocr",
            _easyocr_local_root(),
            language_codes=easyocr_language_codes(language_code),
            initialize=True,
            allow_download=download_enabled,
        )
        _EASY_OCR_IMPORT_ERROR = None if available else error
        return available
    return _get_easyocr_reader(language_code, download_enabled=download_enabled) is not None


def easyocr_status(language_code="en"):
    from component_runtime import managed_runtime
    managed = managed_runtime('easyocr')
    available = language_code in _easyocr_installed_language_codes()
    if available and not managed and not _native_ocr_worker_path():
        from importlib.machinery import PathFinder
        paths = [*sys.path, *_easyocr_local_candidate_paths()]
        available = PathFinder.find_spec('easyocr', paths) is not None
    return available, "" if available else "EasyOCR runtime or models are not installed"


def _recognize_easyocr_variants(pil_variants, language_code, context, session_id, status_callback=None, cancel_check=None, join_paragraphs=False):
    if _native_ocr_worker_enabled():
        try:
            return _recognize_with_native_ocr_worker(
                "easyocr",
                pil_variants,
                context,
                session_id,
                language_code=language_code,
                status_callback=status_callback,
                join_paragraphs=join_paragraphs,
                cancel_check=cancel_check,
            )
        except Exception as exc:
            _log_ocr_exception(f"[OCR:{session_id}] EasyOCR worker failed", exc)
            return "", "easyocr_unavailable"
    if status_callback:
        language_codes = ", ".join(easyocr_language_codes(language_code))
        status_callback(f"EasyOCR: preparing {language_codes}")
    reader = _get_easyocr_reader(language_code)
    if reader is None:
        return "", "easyocr_unavailable"

    auto_candidates = []
    best_reason = "easyocr_empty"
    for label, pil_image in pil_variants or []:
        if cancel_check and cancel_check():
            logging.info(f"[OCR:{session_id}] EasyOCR interrupted before variant={label}; context={context}")
            break
        try:
            image = pil_image.convert("RGB") if getattr(pil_image, "mode", "") != "RGB" else pil_image
            import numpy as np
            started = time.perf_counter()
            output = reader.readtext(np.array(image), detail=1, paragraph=False)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            if cancel_check and cancel_check():
                logging.info(f"[OCR:{session_id}] EasyOCR interrupted after variant={label}; context={context}")
                break
            items = _parse_easyocr_output(output)
            text = ocr_text_from_items(items, join_paragraphs=join_paragraphs)
            confidences = [item[2] for item in items if item[2] > 0]
            avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
            reject_reason = ""
            if text and avg_confidence and avg_confidence < 0.20:
                reject_reason = "low_easyocr_confidence"
            candidate = _make_auto_ocr_candidate(
                text,
                engine="easyocr",
                language_code=language_code,
                image_label=label,
                confidence=avg_confidence,
                boxes_count=len(items),
                elapsed_ms=elapsed_ms,
                reject_reason=reject_reason,
            )
            auto_candidates.append(candidate)
            if candidate.reject_reason:
                best_reason = candidate.reject_reason
        except Exception as exc:
            best_reason = "easyocr_error"
            _log_ocr_exception(f"[OCR:{session_id}] EasyOCR variant={label}; context={context} failed", exc)

    selected, selector_reason = _select_best_auto_ocr_candidate(
        auto_candidates,
        session_id=session_id,
        context=f"EasyOCR {context}",
    )
    if selected is not None:
        return selected.text, ""
    if selector_reason:
        best_reason = selector_reason
    return "", best_reason


def _ocr_debug_artifacts_enabled():
    try:
        return get_cached_ocr_config().get("debug_ocr_artifacts", False) is True
    except Exception:
        return False

def _cleanup_old_debug_artifacts(max_files=80):
    try:
        artifact_dir = get_debug_artifact_dir()
        files = [
            os.path.join(artifact_dir, name)
            for name in os.listdir(artifact_dir)
            if name.lower().endswith((".png", ".txt"))
        ]
        if len(files) <= max_files:
            return
        files.sort(key=lambda path: os.path.getmtime(path))
        for path in files[:max(0, len(files) - max_files)]:
            try:
                os.remove(path)
            except Exception:
                pass
    except Exception:
        pass

def _safe_artifact_label(label):
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(label or "artifact"))

def _save_pixmap_debug(pixmap, session_id, label, force=False):
    try:
        if not force and not _ocr_debug_artifacts_enabled():
            return ""
        if pixmap is None or pixmap.isNull():
            return ""
        _cleanup_old_debug_artifacts()
        filename = f"{session_id}-{_safe_artifact_label(label)}.png"
        path = os.path.join(get_debug_artifact_dir(), filename)
        if pixmap.save(path, "PNG"):
            logging.info(f"[OCR:{session_id}] saved pixmap artifact {label}: {path}")
            return path
    except Exception as e:
        logging.warning(f"[OCR:{session_id}] failed to save pixmap artifact {label}: {e}")
    return ""

def _save_pil_debug(image, session_id, label, force=False):
    try:
        if not force and not _ocr_debug_artifacts_enabled():
            return ""
        if image is None:
            return ""
        _cleanup_old_debug_artifacts()
        filename = f"{session_id}-{_safe_artifact_label(label)}.png"
        path = os.path.join(get_debug_artifact_dir(), filename)
        image.save(path)
        logging.info(f"[OCR:{session_id}] saved PIL artifact {label}: {path}")
        return path
    except Exception as e:
        logging.warning(f"[OCR:{session_id}] failed to save PIL artifact {label}: {e}")
    return ""

def _normalize_app_language_code(code, fallback="en", allow_universal=False, allow_auto=False):
    code = str(code or "").lower()
    if allow_universal and code == "universal":
        return code
    if allow_auto and code == "auto":
        return code
    return code if code in APP_LANGUAGE_CODES else fallback

def _configured_ocr_translate_pair(config=None, source_code=None):
    config = config or get_cached_ocr_config()
    source = _normalize_app_language_code(
        source_code or config.get("ocr_translate_source_language") or config.get("last_ocr_language"),
        "en",
    )
    target = default_target_for_source(source, config.get("ocr_translate_target_language"))
    return source, target

def _combo_data_to_ocr_language(data, fallback="ru"):
    if isinstance(data, (tuple, list)) and data:
        data = data[0]
    return _normalize_app_language_code(data, fallback)

def _combo_data_to_translate_pair(data, config=None):
    config = config or get_cached_ocr_config()
    if isinstance(data, (tuple, list)) and len(data) >= 2:
        source = _normalize_app_language_code(data[0], "en")
        target = _normalize_app_language_code(data[1], default_target_for_source(source))
        if source == target:
            target = default_target_for_source(source)
        return source, target
    source, _target = _configured_ocr_translate_pair(config, data)
    return source, default_target_for_source(source, config.get("ocr_translate_target_language"))


from easyocr_models import (LANGUAGE_GROUPS as _EASYOCR_MODEL_GROUP_BY_LANGUAGE,
                            MODEL_FILE_VARIANTS as _EASYOCR_MODEL_FILE_VARIANTS)


def _python_package_file_present(candidate_paths, package_names):
    for root in candidate_paths:
        for package_name in package_names:
            package_path = os.path.join(root, package_name)
            if os.path.isfile(package_path + ".py") or os.path.isfile(os.path.join(package_path, "__init__.py")):
                return True
    return False


def _tesseract_reported_languages(tess_cmd):
    """Language codes Tesseract itself reports.

    A distribution package keeps its tessdata somewhere the app cannot guess
    (`/usr/share/tesseract-ocr/<version>/tessdata` on Debian), so asking the
    binary is the only portable way to enumerate languages. The directory scan
    below still covers the portable Windows install, where tessdata sits next to
    the executable.
    """
    if not tess_cmd:
        return set()
    from component_runtime import tesseract_generation
    generation = tesseract_generation(tess_cmd)
    if generation:
        return {code for code in generation[2]['languages']
                if _tesseract_model_present(generation[1] / 'runtime/tessdata', code)}
    try:
        completed = subprocess.run(
            [tess_cmd, "--list-langs"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            env=platform_support.system_subprocess_env(),
            **platform_support.no_window_kwargs(),
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        logging.debug(f"tesseract --list-langs failed: {exc}")
        return set()
    if completed.returncode != 0:
        return set()
    # The first line is a header such as "List of available languages (3):".
    lines = (completed.stdout or "").splitlines()
    codes = {line.strip() for line in lines[1:] if line.strip()}
    header_dir = re.search(r'"([^"]+)"', lines[0]) if lines else None
    directory = header_dir.group(1) if header_dir else os.environ.get('TESSDATA_PREFIX')
    if directory and os.path.isdir(directory):
        return {code for code in codes if _tesseract_model_present(directory, code)}
    return codes


def _tesseract_installed_language_codes():
    try:
        tess_cmd = ScreenCaptureOverlay.get_tesseract_cmd()
    except Exception:
        tess_cmd = None
    if not tess_cmd or not os.path.isfile(tess_cmd):
        return []
    reported = _tesseract_reported_languages(tess_cmd)
    from component_runtime import tesseract_generation
    data_dirs = []
    if not tesseract_generation(tess_cmd):
        data_dirs = _tesseract_data_directories(tess_cmd)
        if platform_support.IS_WINDOWS:
            data_dirs.insert(0, os.environ.get('TESSDATA_PREFIX', ''))
    result = []
    for language in APP_LANGUAGES:
        code = tesseract_language_code(language.code)
        if code in reported:
            result.append(language.code)
            continue
        if any(path and _tesseract_model_present(path, code) for path in data_dirs):
            result.append(language.code)
    return result


def _easyocr_installed_language_codes():
    from component_runtime import managed_runtime
    from component_easyocr import legacy_disabled
    from easyocr_models import installed_languages
    root = _easyocr_local_root()
    runtime = managed_runtime('easyocr')
    if runtime:
        receipt = runtime['receipt']
        return installed_languages(root, [language.code for language in APP_LANGUAGES],
            model_files=receipt.get('model_files'),language_groups=receipt.get('language_groups'))
    if legacy_disabled():
        return []
    if not _python_package_file_present(_easyocr_local_candidate_paths(root), ("easyocr",)):
        return []
    model_dir = os.path.join(root, "models")
    if not os.path.isfile(os.path.join(model_dir, "craft_mlt_25k.pth")):
        return []
    result = []
    for language in APP_LANGUAGES:
        easy_codes = easyocr_language_codes(language.code)
        primary_code = easy_codes[0] if easy_codes else language.code
        group = _EASYOCR_MODEL_GROUP_BY_LANGUAGE.get(
            primary_code,
            _EASYOCR_MODEL_GROUP_BY_LANGUAGE.get(language.code),
        )
        groups = [group] if group else []
        installed = bool(groups) and all(
            any(os.path.isfile(os.path.join(model_dir, filename)) for filename in _EASYOCR_MODEL_FILE_VARIANTS[group])
            for group in groups
        )
        if installed:
            result.append(language.code)
    return result


def _rapidocr_installed_language_codes():
    from rapidocr_models import installed_languages
    if _BAND_READER:
        root, managed, modern = _rapidocr_model_inventory()
        if managed:
            return [code for code in modern if code in APP_LANGUAGE_CODES]
    else:
        root = _rapidocr_local_root()
        modern = installed_languages(root)
    backend_present = _python_package_file_present(
        _rapidocr_local_candidate_paths(root) + list(sys.path), ('rapidocr',))
    bundled = getattr(sys, 'frozen', False) and os.path.isfile(_native_ocr_worker_path())
    if modern and (backend_present or bundled):
        return [code for code in modern if code in APP_LANGUAGE_CODES]
    if backend_present or (bundled and os.path.isdir(os.path.join(str(getattr(sys, '_MEIPASS', '')), 'rapidocr'))):
        # A modern backend without its explicit assets must be repaired; do not
        # advertise its upstream default (which can change between versions).
        return []
    if getattr(sys, "frozen", False):
        bundled_worker = _native_ocr_worker_path()
        if os.path.isfile(bundled_worker):
            # ClicknTranslate.spec embeds RapidOCR, ONNX Runtime and the shared
            # English/Chinese PP-OCR models in this isolated worker.
            return [code for code in ("en", "zh") if code in APP_LANGUAGE_CODES]
    if not _python_package_file_present(
        _rapidocr_local_candidate_paths(root),
        ("rapidocr", "rapidocr_onnxruntime"),
    ):
        return []
    # The bundled RapidOCR recognizer is one shared Chinese + English model.
    return [code for code in ("en", "zh") if code in APP_LANGUAGE_CODES]


def installed_ocr_language_codes(engine=None, config=None):
    """Return only OCR languages usable by the selected local engine."""
    config = config or get_cached_ocr_config()
    engine_name = usable_ocr_engine(
        engine or config.get("ocr_engine", platform_support.default_ocr_engine())
    ).strip().lower()
    from api_providers import VISION_ENGINES
    if engine_name in {name.lower() for name in VISION_ENGINES}:
        return [language.code for language in APP_LANGUAGES]
    if engine_name == "apple vision":
        from macos_ocr import language_codes
        return language_codes()
    if engine_name in {"rapid", "rapidocr"}:
        return _rapidocr_installed_language_codes()
    if engine_name in {"easy", "easyocr"}:
        return _easyocr_installed_language_codes()
    if engine_name == "tesseract":
        return _tesseract_installed_language_codes()

    available_tags = [str(tag or "").lower() for tag in _get_available_windows_ocr_language_tags()]
    result = []
    for language in APP_LANGUAGES:
        expected = windows_ocr_tag(language.code).lower()
        primary = expected.split("-", 1)[0]
        if any(tag == expected or tag.split("-", 1)[0] == primary for tag in available_tags):
            result.append(language.code)
    return result


def _installed_argos_translation_pairs():
    try:
        import translater
        return {
            (source, target)
            for source, target in translater.argos_installed_translation_pairs_fast()
            if source in APP_LANGUAGE_CODES and target in APP_LANGUAGE_CODES
        }
    except Exception as exc:
        logging.warning(f"Could not inspect installed Argos packages: {exc}")
        return set()


def direct_vision_provider(config=None):
    """The image route can translate without the separate text translator."""
    config = config if config is not None else get_cached_ocr_config()
    from api_providers import VISION_ENGINES, profile
    provider = {name.lower(): key for name, key in VISION_ENGINES.items()}.get(
        str(config.get("ocr_engine", "")).strip().lower())
    if provider:
        item = profile(provider, config)
        if item['vision'] and item['direct']:
            return provider
    return None


def _translation_targets_for_source(source_code, config=None):
    config = config or get_cached_ocr_config()
    engine_name = str(config.get("translator_engine", "Google")).strip().lower()
    if engine_name == "argos" and not direct_vision_provider(config):
        pairs = _installed_argos_translation_pairs()
        return [language.code for language in APP_LANGUAGES if (source_code, language.code) in pairs]
    return [language.code for language in APP_LANGUAGES if language.code != source_code]


def _capture_translation_choice(config, installed, source, target):
    """Match the shortcut picker without probing the Argos directory per source."""
    installed = set(installed)
    routes = None
    if (installed and str(config.get("translator_engine", "")).strip().lower() == "argos"
            and not direct_vision_provider(config)):
        routes = _installed_argos_translation_pairs()
        installed.intersection_update(src for src, dst in routes if src != dst)
    sources = [language.code for language in APP_LANGUAGES if language.code in installed]
    return sources, available_translation_pair(source, target, sources, routes)


def _ocr_translate_options_from_config(config=None):
    config = config or get_cached_ocr_config()
    installed_sources = set(installed_ocr_language_codes(config=config))
    engine_name = str(config.get("translator_engine", "Google")).strip().lower()
    if engine_name == "argos" and not direct_vision_provider(config):
        pairs = _installed_argos_translation_pairs()
        return [
            (source, target)
            for source, target in sorted(pairs)
            if source in installed_sources
        ]
    return [
        pair
        for pair in ocr_translate_options(config.get("ocr_translate_target_language"))
        if pair[0] in installed_sources
    ]

def _find_translate_pair_index(combo, source_code, target_code=None):
    for i in range(combo.count()):
        source, target = _combo_data_to_translate_pair(combo.itemData(i))
        if source == source_code and (target_code is None or target == target_code):
            return i
    return -1

def _write_ocr_config_updates(updates):
    config_path = get_data_file("config.json")
    try:
        try:
            with open(config_path, 'r', encoding='utf-8-sig') as f:
                config = json.load(f)
        except FileNotFoundError:
            config = {}
        if not isinstance(config, dict):
            raise ValueError('Invalid config root')
        source = next((updates[key] for key in ('last_ocr_language',
                      'ocr_translate_source_language', 'fullscreen_translate_from')
                      if key in updates and config.get(key) != updates[key]), None)
        config.update(updates)
        from atomic_storage import write_json
        write_json(config_path, config, indent=4)
        invalidate_ocr_config_cache()
        # Keep the live main window in sync. Otherwise a later save from the
        # settings screen can overwrite a language pair that the OCR/fullscreen
        # overlay has already persisted to disk.
        for module_name in ("main", "__main__"):
            module = sys.modules.get(module_name)
            if module is None:
                continue
            window = getattr(module, "_main_window_ref", None)
            live_config = getattr(window, "config", None)
            if isinstance(live_config, dict):
                live_config.update(updates)
            invalidate = getattr(module, "invalidate_config_cache", None)
            if callable(invalidate):
                invalidate()
        if source is not None:
            from ocr_readiness import selected
            selected(config, language=source)
        return True
    except Exception as e:
        logging.warning(f"Failed to save OCR config updates: {e}")
        return False


def _remove_auto_mode_from_config(config):
    if not isinstance(config, dict):
        return {}
    updates = {}
    if str(config.get("last_ocr_language", "")).lower() in {"auto", "universal"}:
        updates["last_ocr_language"] = "ru"
    for key in ("ocr_translate_source_language", "fullscreen_translate_from"):
        if str(config.get(key, "")).lower() in {"auto", "universal"}:
            updates[key] = "en"
    if updates:
        config.update(updates)
    return updates


# --- Кэширование конфигурации ---
_ocr_config_cache = None
_ocr_config_revision = None


def invalidate_ocr_config_cache():
    """Force the next OCR action to read settings freshly from disk."""
    global _ocr_config_cache, _ocr_config_revision
    _ocr_config_cache = None
    _ocr_config_revision = None

def get_cached_ocr_config():
    """Возвращает закэшированную конфигурацию OCR."""
    global _ocr_config_cache, _ocr_config_revision
    config_path = get_data_file("config.json")
    from atomic_storage import read_cached_settings, write_json

    def prepare(values):
        if _remove_auto_mode_from_config(values):
            try:
                write_json(config_path, values, indent=4)
            except OSError as error:
                logging.warning("Failed to remove AUTO OCR config values: %s", error)
        return values

    _ocr_config_cache, _ocr_config_revision = read_cached_settings(
        config_path, _ocr_config_cache, _ocr_config_revision, default=dict, prepare=prepare)
    return _ocr_config_cache

def load_ocr_config():
    return get_cached_ocr_config().get("ocr_language", "ru")


def ocr_dim_strength(config=None):
    """Return the user-facing dim amount as a safe 0..80 percentage."""
    source = config if isinstance(config, dict) else get_cached_ocr_config()
    try:
        value = int(source.get("ocr_dim_strength", 60))
    except (TypeError, ValueError):
        value = 60
    return max(0, min(80, value))

def _save_translation_history_sync(original_text, translated_text, language, *, submitted=None):
    """Синхронная запись в историю переводов (выполняется в отдельном потоке)."""
    try:
        config = get_cached_ocr_config()
    except Exception:
        return
    if not config.get("history", True):
        return
    try:
        history_file = get_data_file("translation_history.json")
        from history_storage import append_record
        append_record(history_file, {
            "timestamp": datetime.now().isoformat(),
            "language": language,
            "original": original_text,
            "translated": translated_text
        }, submitted=submitted)
    except Exception as error:
        logging.error("Translation history save refused; existing data preserved (%s)", type(error).__name__)

def save_translation_history(original_text, translated_text, language):
    """Асинхронно сохранить перевод в историю (не блокирует UI)."""
    if get_cached_ocr_config().get('history', True):
        from history_storage import queue_write
        queue_write(_save_translation_history_sync, original_text, translated_text, language)

async def run_ocr_with_engine(bitmap, engine):
    debug_log("run_ocr_with_engine called")
    debug_log(f"bitmap_present={bitmap is not None}, engine_type={type(engine).__name__}")
    try:
        # Ensure the bitmap is valid
        if bitmap is None:
            debug_log("ERROR: Bitmap is None!")
            return None

        debug_log("Calling engine.recognize_async...")
        result = await engine.recognize_async(bitmap)
        debug_log(f"recognize_async returned; result_present={result is not None}")

        if result:
            # Проверяем lines через try/except (hasattr вызывает ошибку импорта collections)
            try:
                lines = result.lines
                line_count = len(lines) if lines else 0
                debug_log(f"Lines count: {line_count}")
                if line_count > 0 and _ocr_debug_artifacts_enabled():
                    for i, line in enumerate(lines):
                        if i >= 3:
                            break
                        debug_log(f"Line {i}: {_text_preview(line.text)}")
                return result
            except AttributeError:
                debug_log("ERROR: Result has no 'lines' attribute")
                return None
            except Exception as e:
                _log_ocr_exception("Error accessing OCR lines", e)
                return result  # Возвращаем result даже если не можем получить lines
        else:
            debug_log("ERROR: recognize_async returned None")
            return None
    except Exception as e:
        _log_ocr_exception("run_ocr_with_engine failed", e)
        return None

def usable_ocr_engine(engine):
    """Map a configured engine onto one that exists on this platform.

    A config written on Windows names the WinRT engine, which no other system
    has. Without this the OCR flow would take the Windows path and report a
    missing engine instead of simply using the platform default.
    """
    name = str(engine or "").strip()
    from api_providers import VISION_ENGINES
    if name.lower() in {label.lower() for label in VISION_ENGINES}:
        return name
    if name.lower() in platform_support.available_ocr_engines():
        return name
    default = platform_support.default_ocr_engine()
    if name:
        logging.info(f"OCR engine {name!r} is not available on this platform; using {default}.")
    return default


class _CaptureRequestDeclined(Exception):
    """A permission decision, lost display or newer mode stopped the capture."""


def _capture_display_state(screen):
    """Keep global points and the backing pixel scale consistent across a grab."""
    if screen is None:
        return None
    try:
        bounds = screen.geometry()
        return (bounds, screen.devicePixelRatio()) if bounds.isValid() else None
    except RuntimeError:
        # A portal may dispatch screenRemoved and destroy the QScreen while
        # its permission dialog owns a nested event loop.
        return None


def _watch_capture_display(overlay, screen, state):
    overlay._captured_display = state
    if isinstance(screen, QtGui.QScreen) and getattr(overlay, '_watched_display', None) is not screen:
        overlay._watched_display = screen
        screen.geometryChanged.connect(overlay._display_changed)
        screen.logicalDotsPerInchChanged.connect(overlay._display_changed)
        screen.physicalDotsPerInchChanged.connect(overlay._display_changed)


def grab_screen_pixmap(screen, x=0, y=0, width=-1, height=-1, *, capture_mode=None):
    """Grab (part of) `screen`.

    Windows and X11 read the root window through Qt. Wayland refuses that, so
    linux_capture routes the grab through the desktop portal or a compositor
    helper, and the result is cropped to the requested rectangle here.
    """
    if screen is None:
        return QtGui.QPixmap()
    if platform_support.IS_MAC:
        from macos_desktop import permission_granted
        if not permission_granted("screen"):
            if capture_mode is not None:
                raise _CaptureRequestDeclined("macOS Screen Recording permission is unavailable")
            return QtGui.QPixmap()
        from macos_capture import grab_qt_display
        pixels = grab_qt_display(screen, x, y, width, height)
        if pixels.isNull() and capture_mode is not None:
            raise _CaptureRequestDeclined("The selected macOS display is unavailable")
        return pixels
    wants_region = width > 0 and height > 0
    if platform_support.IS_LINUX and platform_support.is_wayland():
        import linux_capture

        try:
            pixmap = linux_capture.grab_screen(screen, capture_mode=capture_mode)
        except linux_capture.CaptureError as exc:
            if capture_mode is not None and isinstance(exc, linux_capture.CaptureDeclined):
                raise _CaptureRequestDeclined(str(exc)) from exc
            logging.error(f"Screen capture is unavailable: {exc}")
            return QtGui.QPixmap()
        if pixmap.isNull() or not wants_region:
            return pixmap
        return crop_frozen_pixmap(pixmap, QtCore.QRect(x, y, width, height))
    if wants_region:
        return screen.grabWindow(0, x, y, width, height)
    return screen.grabWindow(0)


def crop_frozen_pixmap(pixmap, logical_rect):
    """Convert overlay coordinates to device pixels without losing Retina detail."""
    from capture_regions import scaled_pixel_rect
    ratio = float(pixmap.devicePixelRatioF() or 1.0)
    logical_bounds = QtCore.QRect(0, 0, round(pixmap.width() / ratio), round(pixmap.height() / ratio))
    clipped = logical_rect.intersected(logical_bounds)
    if clipped.isEmpty():
        return QtGui.QPixmap()
    pixels = scaled_pixel_rect(clipped, ratio).intersected(pixmap.rect())
    return pixmap.copy(pixels) if not pixels.isEmpty() else QtGui.QPixmap()


def load_image_from_pil(pil_image):
    # Используем предзагруженные winrt модули
    if not _WINRT_AVAILABLE:
        return None
    pil_image = pil_image.convert("RGBA")
    data_writer = winrt_streams.DataWriter()
    byte_data = pil_image.tobytes()
    _write_data_writer_bytes(data_writer, byte_data)
    bitmap = winrt_imaging.SoftwareBitmap(winrt_imaging.BitmapPixelFormat.RGBA8, pil_image.width, pil_image.height)
    bitmap.copy_from_buffer(data_writer.detach_buffer())
    return bitmap

# Cache for Windows OCR engines per language tag
_OCR_ENGINE_CACHE = {}
_OVERLAY_POOL = {"ocr": None, "copy": None, "translate": None}
_WINDOWS_OCR_MISSING_NOTICE_SHOWN = set()


def _write_data_writer_bytes(data_writer, byte_data):
    try:
        data_writer.write_bytes(byte_data)
    except TypeError:
        data_writer.write_bytes(list(byte_data))


def _get_windows_ocr_engine(lang_tag: str):
    """Получить Windows OCR движок для указанного языка."""
    global _WINRT_AVAILABLE

    debug_log(f"_get_windows_ocr_engine called with lang_tag={lang_tag}")
    debug_log(f"_WINRT_AVAILABLE = {_WINRT_AVAILABLE}")

    if not _WINRT_AVAILABLE:
        debug_log(f"FAILED: WinRT not available. Error was: {_WINRT_ERROR}")
        if platform_support.supports_windows_ocr():
            logging.error("WinRT modules are not available")
        else:
            # WinRT is a Windows API; its absence elsewhere is normal, not a fault.
            logging.debug("WinRT is not available on this platform; another OCR engine is used")
        return None

    try:
        debug_log("Getting Language and OcrEngine classes...")
        # Используем предзагруженные модули
        Language = winrt_glob.Language
        OcrEngine = winrt_ocr.OcrEngine
        debug_log(f"Language={Language}, OcrEngine={OcrEngine}")

        # Prefer the exact installed WinRT tag before probing.  Windows exposes
        # Simplified Chinese as zh-Hans-CN on some builds even though the DISM
        # capability is named zh-CN.  Creating the generic tag can otherwise
        # select the wrong regional engine or return an unusable instance.
        available_tags = _get_available_windows_ocr_language_tags()
        available_by_tag = {
            str(tag).lower(): str(tag)
            for tag in available_tags
            if str(tag).strip()
        }
        matched_tag = _match_available_windows_ocr_tag(lang_tag, available_by_tag)
        if matched_tag:
            lang_tag = matched_tag

        # Check if language is supported
        debug_log(f"Checking if language {lang_tag} is supported...")
        is_supported = OcrEngine.is_language_supported(Language(lang_tag))
        debug_log(f"is_language_supported = {is_supported}")

        if not is_supported:
            primary_subtag = str(lang_tag).split("-", 1)[0].lower()
            for available_tag in _get_available_windows_ocr_language_tags():
                if str(available_tag).split("-", 1)[0].lower() != primary_subtag:
                    continue
                try:
                    if OcrEngine.is_language_supported(Language(available_tag)):
                        logging.info(
                            f"Windows OCR language {lang_tag} is not installed; "
                            f"using installed regional variant {available_tag}"
                        )
                        lang_tag = available_tag
                        is_supported = True
                        break
                except Exception:
                    continue

        if not is_supported:
            debug_log(f"Language {lang_tag} not supported by Windows OCR")
            logging.warning(f"Windows OCR language {lang_tag} is not installed")
            return None

        if lang_tag not in _OCR_ENGINE_CACHE:
            debug_log(f"Creating new OCR engine for {lang_tag}...")
            lang = Language(lang_tag)
            engine = OcrEngine.try_create_from_language(lang)
            debug_log(f"Engine created: {engine}")
            if engine:
                _OCR_ENGINE_CACHE[lang_tag] = engine
                debug_log(f"SUCCESS: OCR engine cached for {lang_tag}")
            else:
                debug_log("FAILED: OcrEngine.try_create_from_language returned None")

        result = _OCR_ENGINE_CACHE.get(lang_tag)
        debug_log(f"Returning engine: {result}")
        return result
    except Exception as e:
        debug_log(f"EXCEPTION in _get_windows_ocr_engine: {e}")
        import traceback
        debug_log(traceback.format_exc())
        return None

def _get_available_windows_ocr_language_tags():
    if not _WINRT_AVAILABLE:
        return []
    try:
        available_langs = getattr(winrt_ocr.OcrEngine, "available_recognizer_languages", None)
        if available_langs is None:
            getter = getattr(winrt_ocr.OcrEngine, "get_available_recognizer_languages", None)
            available_langs = getter() if callable(getter) else None
        if available_langs is None:
            return []
        get_at = getattr(available_langs, "get_at", None)
        if not callable(get_at):
            return [language.language_tag for language in available_langs]
        count = getattr(available_langs, "size", None)
        if count is None:
            count = len(available_langs)
        return [get_at(i).language_tag for i in range(count)]
    except Exception as e:
        logging.warning(f"Failed to list available Windows OCR languages: {e}")
        return []

# Cache for universal OCR engine
_UNIVERSAL_OCR_ENGINE = None

def _get_universal_ocr_engine():
    """Получить OCR движок по языкам профиля Windows, затем fallback на en-US/первый доступный."""
    global _UNIVERSAL_OCR_ENGINE, _WINRT_AVAILABLE

    debug_log("_get_universal_ocr_engine called")

    if _UNIVERSAL_OCR_ENGINE is not None:
        debug_log("Returning cached universal OCR engine")
        return _UNIVERSAL_OCR_ENGINE

    if not _WINRT_AVAILABLE:
        debug_log(f"FAILED: WinRT not available. Error was: {_WINRT_ERROR}")
        if platform_support.supports_windows_ocr():
            logging.error("WinRT modules are not available")
        else:
            # WinRT is a Windows API; its absence elsewhere is normal, not a fault.
            logging.debug("WinRT is not available on this platform; another OCR engine is used")
        return None

    try:
        OcrEngine = winrt_ocr.OcrEngine
        Language = winrt_glob.Language

        profile_getter = getattr(OcrEngine, "try_create_from_user_profile_languages", None)
        if callable(profile_getter):
            debug_log("Trying OCR engine from user profile languages...")
            try:
                engine = profile_getter()
                if engine:
                    _UNIVERSAL_OCR_ENGINE = engine
                    debug_log("SUCCESS: Using user profile OCR engine")
                    return engine
            except Exception as e:
                debug_log(f"User profile OCR engine failed: {e}")

        # Fallback: en-US хорошо работает с цифрами и латиницей.
        debug_log("Using en-US for universal mode (best for numbers)...")
        try:
            if OcrEngine.is_language_supported(Language("en-US")):
                engine = OcrEngine.try_create_from_language(Language("en-US"))
                if engine:
                    _UNIVERSAL_OCR_ENGINE = engine
                    debug_log("SUCCESS: Using en-US as universal engine")
                    return engine
        except Exception as e:
            debug_log(f"en-US failed: {e}")

        # Fallback: любой доступный язык
        debug_log("Falling back to first available language...")
        available_langs = getattr(OcrEngine, "available_recognizer_languages", None)
        if available_langs is None:
            getter = getattr(OcrEngine, "get_available_recognizer_languages", None)
            available_langs = getter() if callable(getter) else None
        available_count = getattr(available_langs, "size", 0) if available_langs is not None else 0
        if available_count > 0:
            first_lang = available_langs.get_at(0)
            debug_log(f"Using fallback language: {first_lang.language_tag}")
            engine = OcrEngine.try_create_from_language(first_lang)
            if engine:
                _UNIVERSAL_OCR_ENGINE = engine
                return engine

        debug_log("ERROR: No OCR languages available")
        return None
    except Exception as e:
        debug_log(f"EXCEPTION in _get_universal_ocr_engine: {e}")
        import traceback
        debug_log(traceback.format_exc())
        return None


def qimage_to_softwarebitmap(qimage):
    debug_log("qimage_to_softwarebitmap called")
    debug_log(f"qimage = {qimage}, isNull = {qimage.isNull() if qimage else 'N/A'}")

    # Convert QImage (RGBA8888) to SoftwareBitmap without PIL
    if not _WINRT_AVAILABLE:
        debug_log("ERROR: WINRT not available in qimage_to_softwarebitmap")
        return None

    try:
        qimg = qimage.convertToFormat(QtGui.QImage.Format_RGBA8888)
        width = qimg.width()
        height = qimg.height()
        debug_log(f"Image size: {width}x{height}")

        ptr = qimg.constBits()
        ptr.setsize(qimg.byteCount())
        debug_log(f"Byte count: {qimg.byteCount()}")

        data_writer = winrt_streams.DataWriter()
        _write_data_writer_bytes(data_writer, bytes(ptr))

        bitmap = winrt_imaging.SoftwareBitmap(winrt_imaging.BitmapPixelFormat.RGBA8, width, height)
        bitmap.copy_from_buffer(data_writer.detach_buffer())
        debug_log(f"SoftwareBitmap created: {bitmap}")

        return bitmap
    except Exception as e:
        debug_log(f"EXCEPTION in qimage_to_softwarebitmap: {e}")
        import traceback
        debug_log(traceback.format_exc())
        return None

def _windows_ocr_max_image_dimension():
    try:
        return int(getattr(winrt_ocr.OcrEngine, "max_image_dimension", 0) or 0)
    except Exception:
        return 0

def _limit_qimage_for_windows_ocr(qimage, session_id, label):
    max_dim = _windows_ocr_max_image_dimension()
    if not qimage or qimage.isNull() or max_dim <= 0:
        return qimage
    largest = max(qimage.width(), qimage.height())
    if largest <= max_dim:
        return qimage
    scaled = qimage.scaled(
        max_dim,
        max_dim,
        QtCore.Qt.KeepAspectRatio,
        QtCore.Qt.SmoothTransformation,
    )
    logging.warning(
        f"[OCR:{session_id}] Windows OCR attempt={label} exceeded max image dimension; "
        f"scaled {qimage.width()}x{qimage.height()} -> {scaled.width()}x{scaled.height()} "
        f"(max={max_dim})"
    )
    return scaled


def _windows_ocr_result_to_text(recognized, *, join_paragraphs=False):
    if not recognized:
        return ""
    try:
        lines = recognized.lines
    except AttributeError:
        debug_log("ERROR: recognized has no 'lines' attribute")
        return ""
    except Exception as e:
        _log_ocr_exception("Error accessing recognized OCR lines", e)
        return ""

    if not lines:
        debug_log("recognized.lines is empty")
        return ""

    lines_text = []
    positioned = []
    for line_text, words in windows_ocr_lines(lines):
        line_text = line_text.strip()
        if line_text:
            lines_text.append(line_text)
            if join_paragraphs:
                rects = windows_word_rects(words)
                if rects:
                    left, top = min(r.x for r in rects), min(r.y for r in rects)
                    right, bottom = max(r.x+r.width for r in rects), max(r.y+r.height for r in rects)
                    positioned.append((left, top, right-left, bottom-top, line_text))
                else:
                    positioned.append((None, None, None, None, line_text))
    if join_paragraphs:
        from ocr_paragraphs import paragraph_text, merge_text_lines
        if positioned and all(row[0] is not None for row in positioned):
            return paragraph_text(positioned)
        return merge_text_lines('\n'.join(lines_text))
    return "\n".join(lines_text).strip()


def _auto_ocr_language_codes(config=None):
    config = config or get_cached_ocr_config()
    preferred = [
        config.get("ocr_translate_source_language"),
        config.get("last_ocr_language"),
        "ru",
        "en",
    ]
    preferred.extend(language.code for language in APP_LANGUAGES)

    codes = []
    seen = set()
    for raw_code in preferred:
        code = _normalize_app_language_code(raw_code, "", allow_universal=False, allow_auto=False)
        if code and code not in seen:
            codes.append(code)
            seen.add(code)
    return codes


def _language_script_group(language_code):
    code = (language_code or "").lower()
    if code in {"ru", "uk"}:
        return "cyrillic"
    if code == "zh":
        return "cjk"
    if code == "ja":
        return "japanese"
    if code == "ko":
        return "korean"
    if code == "fa" and _BAND_READER and _RANK_ATTACHED_MARKS.get():
        return "arabic"
    if code == "ar":
        return "arabic"
    if code == "hi":
        return "devanagari"
    return "latin"


def _ocr_script_counts(text):
    counts = {
        "latin": 0,
        "cyrillic": 0,
        "cjk": 0,
        "kana": 0,
        "hangul": 0,
        "arabic": 0,
        "devanagari": 0,
        "other": 0,
    }
    for ch in str(text or ""):
        if "\u0400" <= ch <= "\u04ff":
            counts["cyrillic"] += 1
        elif "\u4e00" <= ch <= "\u9fff":
            counts["cjk"] += 1
        elif "\u3040" <= ch <= "\u30ff":
            counts["kana"] += 1
        elif "\uac00" <= ch <= "\ud7af":
            counts["hangul"] += 1
        elif "\u0600" <= ch <= "\u06ff":
            counts["arabic"] += 1
        elif "\u0900" <= ch <= "\u097f":
            counts["devanagari"] += 1
        elif ("a" <= ch.lower() <= "z") or ("\u00c0" <= ch <= "\u024f") or ("\u1e00" <= ch <= "\u1eff"):
            counts["latin"] += 1
        elif ch.isalpha():
            counts["other"] += 1
    return counts


def _script_match_score(text, language_code):
    counts = _ocr_script_counts(text)
    total_letters = sum(counts.values())
    if total_letters <= 0:
        return 0.0

    group = _language_script_group(language_code)
    if group == "cyrillic":
        matched = counts["cyrillic"]
    elif group == "cjk":
        matched = counts["cjk"]
    elif group == "japanese":
        matched = counts["kana"] + (counts["cjk"] * 0.7)
    elif group == "korean":
        matched = counts["hangul"]
    elif group == "arabic":
        matched = counts["arabic"]
    elif group == "devanagari":
        matched = counts["devanagari"]
    else:
        matched = counts["latin"]

    ratio = matched / max(total_letters, 1)
    score = ratio * 45.0
    if total_letters >= 4 and matched <= 0:
        score -= 35.0
    elif total_letters >= 8 and ratio < 0.35:
        score -= 18.0
    return score


def _score_ocr_text_for_language(text, language_code):
    text = str(text or "").strip()
    if _BAND_READER and _RANK_ATTACHED_MARKS.get():
        from ocr_line_marks import ranking_view
        text = ranking_view(text)
    if not text:
        return float("-inf")

    alnum = sum(1 for ch in text if ch.isalnum())
    alpha = sum(1 for ch in text if ch.isalpha())
    digits = sum(1 for ch in text if ch.isdigit())
    spaces = sum(1 for ch in text if ch.isspace())
    common_punctuation = set(".,:;!?-\u2013\u2014()[]{}\"'`/\\%+\u2116#@&")
    noise = sum(1 for ch in text if not ch.isalnum() and not ch.isspace() and ch not in common_punctuation)
    replacement_chars = text.count("\ufffd")
    tokens = [
        token.strip(".,:;!?-\u2013\u2014()[]{}\"'`/\\%+\u2116#@&")
        for token in text.replace("\n", " ").split()
    ]
    word_tokens = [token for token in tokens if any(ch.isalpha() for ch in token)]

    score = 0.0
    score += alpha * 2.2
    score += digits * 0.5
    score += min(spaces, max(alpha, 1)) * 0.15
    score += min(len(word_tokens), 40) * 1.4
    score -= noise * 1.8
    score -= replacement_chars * 20.0
    score += _script_match_score(text, language_code)
    score += language_likelihood_score(text, language_code) * 3.0

    # Cross-alphabet OCR often produces odd mixed-case tokens (for example,
    # Russian "Привет" read by the English engine as "npneT"). Legitimate
    # title case and all-caps acronyms are left alone.
    mixed_case_tokens = 0
    for token in word_tokens:
        letters = "".join(ch for ch in token if ch.isalpha())
        if not letters or not (any(ch.islower() for ch in letters) and any(ch.isupper() for ch in letters)):
            continue
        if not (letters[0].isupper() and letters[1:].islower()):
            mixed_case_tokens += 1
    score -= mixed_case_tokens * 4.0

    detected = detect_language_code(text)
    if detected == language_code:
        score += 35.0
    elif _language_script_group(detected) == _language_script_group(language_code):
        score += 8.0
    elif alpha >= 4:
        score -= 14.0

    if alnum <= 1:
        score -= 10.0
    if alpha <= 0:
        score -= 8.0
    return score


def _auto_ocr_rejection_reason(text, score):
    text = str(text or "").strip()
    if _BAND_READER and _RANK_ATTACHED_MARKS.get():
        from ocr_line_marks import ranking_view
        text = ranking_view(text)
    if not text:
        return "empty"

    allowed_punctuation = set(".,:;!?-\u2013\u2014()[]{}\"'`/\\%+\u2116#@&_=<>$€£¥|")
    alnum = sum(1 for ch in text if ch.isalnum())
    alpha = sum(1 for ch in text if ch.isalpha())
    digits = sum(1 for ch in text if ch.isdigit())
    noise = sum(1 for ch in text if not ch.isalnum() and not ch.isspace() and ch not in allowed_punctuation)
    compact_len = len(text.replace(" ", "").replace("\n", "").replace("\t", ""))

    if compact_len < 2:
        return "too_short"
    if alnum <= 0:
        return "no_text_signal"
    if noise > max(2, alnum // 2):
        return "too_noisy"
    if alpha <= 0:
        return "" if digits >= 2 and noise <= 1 else "numeric_signal_too_weak"
    if score >= 8.0:
        return ""
    if alnum >= 4 and noise == 0 and score >= 0.0:
        return ""
    return "low_confidence"


def _is_acceptable_auto_ocr_text(text, score):
    return _auto_ocr_rejection_reason(text, score) == ""


@dataclass
class AutoOcrCandidate:
    text: str
    engine: str = ""
    language_code: str = ""
    image_label: str = ""
    confidence: float = 0.0
    boxes_count: int = 0
    elapsed_ms: float = 0.0
    score: float = float("-inf")
    reject_reason: str = ""
    detected_language: str = ""


def _normalized_auto_candidate_text(text):
    return " ".join(str(text or "").split()).strip().lower()


def _is_numeric_auto_candidate(text):
    text = str(text or "").strip()
    alnum = sum(1 for ch in text if ch.isalnum())
    alpha = sum(1 for ch in text if ch.isalpha())
    digits = sum(1 for ch in text if ch.isdigit())
    return alnum >= 2 and digits >= 2 and alpha == 0


def _make_auto_ocr_candidate(
    text,
    engine,
    language_code="",
    image_label="",
    confidence=0.0,
    boxes_count=0,
    elapsed_ms=0.0,
    reject_reason="",
):
    text = str(text or "").strip()
    detected = detect_language_code(text) if text else ""
    generic_score = _score_recognized_text(text)
    if language_code and language_code not in {"auto", "universal"}:
        language_score = _score_ocr_text_for_language(text, language_code)
    elif detected:
        language_score = _score_ocr_text_for_language(text, detected)
    else:
        language_score = generic_score

    score = max(generic_score, language_score)
    try:
        confidence = float(confidence or 0.0)
    except Exception:
        confidence = 0.0
    if confidence > 0:
        score += min(confidence, 1.0) * 42.0
    if boxes_count:
        score += min(int(boxes_count), 16) * 1.4
    if engine == "rapidocr" and boxes_count:
        score += 6.0
    if language_code == "universal" and detected:
        score += 4.0

    reason = reject_reason or _auto_ocr_rejection_reason(text, score)
    return AutoOcrCandidate(
        text=text,
        engine=engine,
        language_code=language_code or "",
        image_label=image_label or "",
        confidence=confidence,
        boxes_count=int(boxes_count or 0),
        elapsed_ms=float(elapsed_ms or 0.0),
        score=score,
        reject_reason=reason,
        detected_language=detected or "",
    )


def _apply_auto_ocr_consensus_bonus(candidates):
    counts = {}
    for candidate in candidates:
        normalized = _normalized_auto_candidate_text(candidate.text)
        if normalized:
            counts[normalized] = counts.get(normalized, 0) + 1
    for candidate in candidates:
        normalized = _normalized_auto_candidate_text(candidate.text)
        duplicates = counts.get(normalized, 0) - 1
        if duplicates > 0:
            candidate.score += min(18.0, duplicates * 8.0)


def _select_best_auto_ocr_candidate(candidates, session_id="unknown", context="AUTO"):
    candidates = list(candidates or [])
    _apply_auto_ocr_consensus_bonus(candidates)
    for candidate in candidates:
        logging.info(
            f"[OCR:{session_id}] {context} candidate; engine={candidate.engine}, "
            f"lang={candidate.language_code or '-'}, detected={candidate.detected_language or '-'}, "
            f"variant={candidate.image_label or '-'}, boxes={candidate.boxes_count}, "
            f"conf={candidate.confidence:.3f}, score={candidate.score:.1f}, "
            f"reject={candidate.reject_reason or '-'}, preview={_text_preview(candidate.text)}"
        )

    accepted = [
        candidate for candidate in candidates
        if candidate.text and not candidate.reject_reason
    ]
    if not accepted:
        reasons = [candidate.reject_reason for candidate in candidates if candidate.reject_reason]
        return None, reasons[0] if reasons else "empty"

    accepted.sort(key=lambda candidate: candidate.score, reverse=True)
    best = accepted[0]
    best_normalized = _normalized_auto_candidate_text(best.text)
    second = next(
        (
            candidate for candidate in accepted[1:]
            if _normalized_auto_candidate_text(candidate.text) != best_normalized
        ),
        None,
    )
    if second is not None and best.score < 72.0 and (best.score - second.score) < 7.0:
        logging.info(
            f"[OCR:{session_id}] {context} rejected ambiguous candidates; "
            f"best={best.score:.1f}/{_text_preview(best.text)}, "
            f"second={second.score:.1f}/{_text_preview(second.text)}"
        )
        return None, "ambiguous_candidates"

    if not _is_numeric_auto_candidate(best.text) and best.score < 34.0:
        logging.info(
            f"[OCR:{session_id}] {context} rejected weak best candidate; "
            f"score={best.score:.1f}, preview={_text_preview(best.text)}"
        )
        return None, "low_confidence"

    logging.info(
        f"[OCR:{session_id}] {context} selected; engine={best.engine}, "
        f"lang={best.language_code or '-'}, variant={best.image_label or '-'}, "
        f"score={best.score:.1f}, preview={_text_preview(best.text)}"
    )
    return best, ""


def _match_available_windows_ocr_tag(expected_tag, available_by_tag):
    expected_key = str(expected_tag or "").lower()
    if expected_key in available_by_tag:
        return available_by_tag[expected_key]

    language_prefix = expected_key.split("-", 1)[0]
    if not language_prefix:
        return ""
    for available_key, available_tag in available_by_tag.items():
        if available_key == language_prefix or available_key.startswith(language_prefix + "-"):
            return available_tag
    return ""


def _windows_auto_ocr_candidates(config=None):
    available_tags = _get_available_windows_ocr_language_tags()
    available_by_tag = {str(tag).lower(): str(tag) for tag in available_tags if str(tag).strip()}
    if not available_by_tag:
        return []

    candidates = []
    seen_tags = set()
    for code in _auto_ocr_language_codes(config):
        tag = _match_available_windows_ocr_tag(windows_ocr_tag(code), available_by_tag)
        tag_key = tag.lower()
        if tag and tag_key not in seen_tags:
            candidates.append((code, tag))
            seen_tags.add(tag_key)
    return candidates


def _coerce_ocr_attempts(attempts_or_bitmap):
    if attempts_or_bitmap is None:
        return []
    if (
        isinstance(attempts_or_bitmap, tuple)
        and len(attempts_or_bitmap) == 2
        and isinstance(attempts_or_bitmap[0], str)
    ):
        label, bitmap = attempts_or_bitmap
        return [(label, bitmap)] if bitmap is not None else []
    if isinstance(attempts_or_bitmap, (list, tuple)):
        attempts = []
        for index, item in enumerate(attempts_or_bitmap):
            if isinstance(item, (list, tuple)) and len(item) == 2:
                label, bitmap = item
            else:
                label, bitmap = f"attempt-{index + 1}", item
            if bitmap is not None:
                attempts.append((str(label), bitmap))
        return attempts
    return [("primary", attempts_or_bitmap)]


def _recognize_with_windows_auto(attempts_or_bitmap, cancel_check=None, session_id="unknown", join_paragraphs=False):
    attempts = _coerce_ocr_attempts(attempts_or_bitmap)
    if not attempts:
        logging.warning(f"[OCR:{session_id}] Windows OCR AUTO has no bitmap attempts.")
        return ""
    if cancel_check is None:
        def cancel_check():
            return False

    candidates = _windows_auto_ocr_candidates()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    auto_candidates = []
    try:
        if candidates:
            for code, tag in candidates:
                if cancel_check():
                    logging.info(f"[OCR:{session_id}] Windows OCR AUTO interrupted before candidate lang={code}, tag={tag}")
                    break
                engine = _get_windows_ocr_engine(tag)
                if engine is None:
                    continue
                for attempt_label, bitmap in attempts:
                    if cancel_check():
                        logging.info(
                            f"[OCR:{session_id}] Windows OCR AUTO interrupted before "
                            f"candidate lang={code}, attempt={attempt_label}"
                        )
                        break
                    try:
                        started = time.perf_counter()
                        recognized = loop.run_until_complete(run_ocr_with_engine(bitmap, engine))
                        elapsed_ms = (time.perf_counter() - started) * 1000.0
                        if cancel_check():
                            logging.info(
                                f"[OCR:{session_id}] Windows OCR AUTO interrupted after "
                                f"candidate lang={code}, attempt={attempt_label}"
                            )
                            break
                        text = _windows_ocr_result_to_text(recognized, join_paragraphs=join_paragraphs)
                        auto_candidates.append(
                            _make_auto_ocr_candidate(
                                text,
                                engine="windows",
                                language_code=code,
                                image_label=attempt_label,
                                elapsed_ms=elapsed_ms,
                            )
                        )
                    except Exception as e:
                        _log_ocr_exception(
                            f"[OCR:{session_id}] Windows OCR AUTO candidate failed; "
                            f"lang={code}, tag={tag}, attempt={attempt_label}", e
                        )
        else:
            logging.warning(
                f"[OCR:{session_id}] Windows OCR AUTO has no installed candidate languages; "
                "falling back to universal engine."
            )

        if not cancel_check():
            try:
                universal_engine = _get_universal_ocr_engine()
                if universal_engine is not None:
                    logging.info(f"[OCR:{session_id}] Windows OCR AUTO running universal/user-profile pass")
                    for attempt_label, bitmap in attempts:
                        if cancel_check():
                            logging.info(
                                f"[OCR:{session_id}] Windows OCR AUTO universal interrupted before attempt={attempt_label}"
                            )
                            break
                        try:
                            started = time.perf_counter()
                            recognized = loop.run_until_complete(run_ocr_with_engine(bitmap, universal_engine))
                            elapsed_ms = (time.perf_counter() - started) * 1000.0
                            if cancel_check():
                                logging.info(
                                    f"[OCR:{session_id}] Windows OCR AUTO universal interrupted after attempt={attempt_label}"
                                )
                                break
                            text = _windows_ocr_result_to_text(recognized, join_paragraphs=join_paragraphs)
                            auto_candidates.append(
                                _make_auto_ocr_candidate(
                                    text,
                                    engine="windows-universal",
                                    language_code="universal",
                                    image_label=attempt_label,
                                    elapsed_ms=elapsed_ms,
                                )
                            )
                        except Exception as e:
                            _log_ocr_exception(
                                f"[OCR:{session_id}] Windows OCR AUTO universal failed; attempt={attempt_label}", e
                            )
            except Exception as e:
                _log_ocr_exception(f"[OCR:{session_id}] Windows OCR AUTO universal setup failed", e)

        selected, reason = _select_best_auto_ocr_candidate(
            auto_candidates,
            session_id=session_id,
            context="Windows OCR AUTO",
        )
        if selected is not None:
            return selected.text
        if cancel_check():
            logging.info(f"[OCR:{session_id}] Windows OCR AUTO stopped after cancellation.")
        else:
            logging.warning(
                f"[OCR:{session_id}] Windows OCR AUTO did not produce a reliable candidate; reason={reason}"
            )
        return ""
    finally:
        try:
            loop.close()
        except Exception:
            pass
        asyncio.set_event_loop(None)


def _band_capture(mode, diagnostics):
    return (_BAND_READER and mode == 'translate' and not diagnostics
            and get_cached_ocr_config().get('ocr_join_paragraphs', True) is True)


def _uniform_band(worker):
    """No glyphs can be distinguished if every original pixel is identical."""
    if not _BAND_READER or not getattr(worker, 'join_paragraphs', False):
        return False
    image = getattr(worker, 'band_image', None)
    if image is None:
        return False
    from PIL import Image
    if not isinstance(image, Image.Image) or image.mode not in ('L', 'RGB', 'RGBA'):
        return False
    if not 0 < image.width <= 1200 or not 0 < image.height <= 220 or 'transparency' in image.info:
        return False
    try:
        ranges = image.getextrema()
    except (ValueError, OSError):
        return False
    if image.mode == 'L':
        return ranges is not None and ranges[0] == ranges[1]
    if image.mode == 'RGBA' and ranges[3] != (255, 255):
        return False
    return all(low == high for low, high in ranges)


def _eligible_band(worker, image, *, multiple=False):
    if (not _BAND_READER or image is None or worker._is_cancelled()
            or not getattr(worker, 'join_paragraphs', False)):
        return False
    from ocr_line_geometry import bands, is_line
    from ocr_line_mode import SUPPORTED
    if worker.language_code not in SUPPORTED:
        return False
    return bands(image) if multiple else is_line(image)


def _finish_windows_views(attempts, image, session_id, cancelled):
    """Build the normal attempts only after the two small views disagree."""
    for label, frame in _area_variants(image, session_id):
        if cancelled():
            break
        plane = frame.convert('L') if frame.mode != 'L' else frame
        raw = plane.tobytes()
        gray = QtGui.QImage(raw, plane.width, plane.height, plane.width,
                            QtGui.QImage.Format_Grayscale8).copy()
        gray = _limit_qimage_for_windows_ocr(gray, session_id, label)
        bitmap = qimage_to_softwarebitmap(gray)
        if bitmap is not None:
            attempts.append((label, bitmap))


def _try_windows_band(worker, engine, loop):
    image = getattr(worker, 'band_image', None)
    if worker.language_code not in ('en', 'ru') or not _eligible_band(worker, image):
        return None
    from ocr_line_windows import consistent_case, views
    readings = []
    for frame in views(image, worker.language_code):
        if worker._is_cancelled():
            return None
        raw = frame.tobytes()
        gray = QtGui.QImage(raw, frame.width, frame.height, frame.width,
                            QtGui.QImage.Format_Grayscale8).copy()
        bitmap = qimage_to_softwarebitmap(gray)
        if bitmap is None:
            return None
        try:
            result = loop.run_until_complete(run_ocr_with_engine(bitmap, engine))
            if worker._is_cancelled() or result is None:
                return None
            value = worker._extract_result_text(result, join_paragraphs=True)
            # A second scale can make the same punctuation or mixed-script
            # mistake. Defer those inputs to full area recognition.
            pattern = r'[А-Яа-яЁё ]+' if worker.language_code == 'ru' else r'[A-Za-z ]+'
            if not value or not re.fullmatch(pattern, value) or not consistent_case(value):
                return None
            readings.append(value)
        finally:
            close = getattr(bitmap, 'close', None)
            if close:
                close()
    if len(readings) == 2 and readings[0] == readings[1]:
        return readings[0]
    return None


def _can_skip_windows_binary(language, attempts, readings, best_text, *, join_paragraphs):
    """Only skip the fourth area pass after two different preparations agree."""
    if join_paragraphs or language not in ("ru", "en") or len(readings) != 3:
        return False
    if tuple(label for label, _ in attempts) != ("raw", "raw", "enhanced", "binary"):
        return False
    # The first raw frame can be empty. A conflicting reading, including
    # case or punctuation, warrants the normal tie-breaking pass.
    raw, normalized, enhanced = readings
    if not 4 <= len(normalized) <= 64 or normalized != enhanced or normalized != best_text:
        return False
    if raw and raw != normalized:
        return False
    pattern = r"[А-Яа-яЁё]+(?: [А-Яа-яЁё]+)*" if language == "ru" else r"[A-Za-z]+(?: [A-Za-z]+)*"
    return re.fullmatch(pattern, normalized) is not None


class OCRWorker(QtCore.QThread):
    result_ready = QtCore.pyqtSignal(str)
    status_update = QtCore.pyqtSignal(str)
    def __init__(self, bitmap, language_code, parent=None, use_universal=False, attempts=None, session_id="unknown"):
        super().__init__(parent)
        self.bitmap = bitmap
        self.language_code = language_code
        self.use_universal = use_universal
        self.session_id = session_id
        self.cancel_requested = False
        self.fallback_pil_variants = []
        self.tesseract_fallback_enabled = False
        self.tesseract_cmd = None
        self.tesseract_fallback_attempted = False
        self.failure_reason = None
        if attempts is None:
            attempts = [("primary", bitmap)]
        self.attempts = [(str(label), attempt_bitmap) for label, attempt_bitmap in attempts if attempt_bitmap is not None]

    def cancel(self):
        self.cancel_requested = True
        self.requestInterruption()

    def _is_cancelled(self):
        return self.cancel_requested or self.isInterruptionRequested()

    @staticmethod
    def _extract_result_text(recognized, *, join_paragraphs=False):
        return _windows_ocr_result_to_text(recognized, join_paragraphs=join_paragraphs)

    def run(self):
        debug_log("OCRWorker.run() started")
        debug_log(f"bitmap_present={self.bitmap is not None}")
        debug_log(f"self.language_code = {self.language_code}")
        debug_log(f"self.use_universal = {self.use_universal}")
        debug_log(f"self.attempts = {[label for label, _bitmap in self.attempts]}")
        loop = None
        try:
            # Выбираем engine в зависимости от режима
            if self.use_universal:
                debug_log("Using Windows OCR AUTO language selection")
                recognized_text = _recognize_with_windows_auto(
                    self.attempts,
                    cancel_check=self._is_cancelled,
                    session_id=self.session_id,
                    join_paragraphs=getattr(self, 'join_paragraphs', False),
                )
                if (
                    not recognized_text
                    and self.tesseract_fallback_enabled
                    and self.fallback_pil_variants
                    and self.tesseract_cmd
                    and not self._is_cancelled()
                ):
                    self.tesseract_fallback_attempted = True
                    tess_lang = tesseract_language_code(self.language_code)
                    logging.info(
                        f"[OCR:{self.session_id}] Windows OCR AUTO empty; running Tesseract fallback; "
                        f"lang={tess_lang}, variants={[label for label, _image in self.fallback_pil_variants]}"
                    )
                    recognized_text = _recognize_tesseract_variants_with_cmd(
                        self.fallback_pil_variants,
                        self.tesseract_cmd,
                        tess_lang,
                        "windows-auto-empty-fallback",
                        self.session_id,
                        status_callback=self.status_update.emit,
                        cancel_check=self._is_cancelled,
                        join_paragraphs=getattr(self, 'join_paragraphs', False),
                    ) or ""
                    if recognized_text:
                        candidate = _make_auto_ocr_candidate(
                            recognized_text,
                            engine="tesseract",
                            language_code=self.language_code,
                            image_label="fallback",
                        )
                        selected, reject_reason = _select_best_auto_ocr_candidate(
                            [candidate],
                            session_id=self.session_id,
                            context="Windows OCR AUTO Tesseract fallback",
                        )
                        if reject_reason:
                            logging.info(
                                f"[OCR:{self.session_id}] Windows OCR AUTO Tesseract fallback rejected; "
                                f"reason={reject_reason}, score={candidate.score:.1f}, "
                                f"preview={_text_preview(recognized_text)}"
                            )
                            recognized_text = ""
                        elif selected is not None:
                            recognized_text = selected.text
                debug_log(f"Emitting AUTO result: {_text_preview(recognized_text)} (len={len(recognized_text)})")
                if not recognized_text and not self._is_cancelled():
                    self.failure_reason = "auto_low_confidence_or_empty"
                if not self._is_cancelled():
                    self.result_ready.emit(recognized_text)
                return
            else:
                lang_tag = windows_ocr_tag(self.language_code)
                debug_log(f"lang_tag = {lang_tag}")
                engine = _get_windows_ocr_engine(lang_tag)

            debug_log(f"engine = {engine}")

            if engine is None:
                debug_log("ERROR: engine is None")
                recognized_text = ""
                if self.tesseract_fallback_enabled and self.fallback_pil_variants and self.tesseract_cmd:
                    self.tesseract_fallback_attempted = True
                    tess_lang = tesseract_language_code(self.language_code)
                    logging.info(
                        f"[OCR:{self.session_id}] Windows OCR engine unavailable; "
                        f"running Tesseract fallback in OCR worker; lang={tess_lang}"
                    )
                    recognized_text = _recognize_tesseract_variants_with_cmd(
                        self.fallback_pil_variants,
                        self.tesseract_cmd,
                        tess_lang,
                        "windows-engine-missing-fallback",
                        self.session_id,
                        status_callback=self.status_update.emit,
                        cancel_check=self._is_cancelled,
                        join_paragraphs=getattr(self, 'join_paragraphs', False),
                    ) or ""
                if not self._is_cancelled():
                    self.result_ready.emit(recognized_text)
                return
            if not self.attempts:
                debug_log("ERROR: no OCR bitmap attempts, emitting empty result")
                self.result_ready.emit("")
                return

            # WinRT async calls run inside this worker only; sharing one global loop
            # across QThreads can crash when two OCR sessions overlap.
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            best_text = ""
            best_score = float("-inf")
            best_label = ""
            if _uniform_band(self):
                self.band_image = None
                if not self._is_cancelled():
                    self.result_ready.emit("")
                return
            if _BAND_READER and getattr(self, 'band_image', None) is not None:
                original = self.band_image
                try:
                    value = _try_windows_band(self, engine, loop)
                except Exception as exc:
                    logging.debug("Windows line view unavailable (%s)", type(exc).__name__)
                    value = None
                finally:
                    self.band_image = None
                if self._is_cancelled():
                    return
                if value:
                    self.screen_route = 'band'
                    self.result_ready.emit(value)
                    return
                _finish_windows_views(self.attempts, original, self.session_id, self._is_cancelled)
            readings = []
            for attempt_label, attempt_bitmap in self.attempts:
                if self._is_cancelled():
                    logging.info(f"[OCR:{self.session_id}] OCR worker interrupted before attempt={attempt_label}")
                    break
                if attempt_label == "binary" and _can_skip_windows_binary(
                    self.language_code, self.attempts, readings, best_text,
                    join_paragraphs=getattr(self, 'join_paragraphs', False),
                ):
                    break
                try:
                    debug_log(f"Calling run_ocr_with_engine for attempt={attempt_label}...")
                    started = time.perf_counter()
                    recognized = loop.run_until_complete(run_ocr_with_engine(attempt_bitmap, engine))
                    elapsed_ms = (time.perf_counter() - started) * 1000.0
                    if self._is_cancelled():
                        logging.info(f"[OCR:{self.session_id}] OCR worker interrupted after attempt={attempt_label}")
                        break
                    debug_log(f"recognized[{attempt_label}]; result_present={recognized is not None}")
                    if not recognized:
                        logging.warning(
                            f"[OCR:{self.session_id}] Windows OCR attempt={attempt_label} returned None; "
                            f"elapsed_ms={elapsed_ms:.1f}"
                        )
                        continue
                    attempt_text = self._extract_result_text(recognized, join_paragraphs=getattr(self, 'join_paragraphs', False))
                    attempt_score = _score_recognized_text(attempt_text)
                    logging.info(
                        f"[OCR:{self.session_id}] Windows OCR attempt={attempt_label}; "
                        f"elapsed_ms={elapsed_ms:.1f}, text_len={len(attempt_text)}, "
                        f"score={attempt_score:.1f}, preview={_text_preview(attempt_text)}"
                    )
                    if attempt_text and attempt_score > best_score:
                        best_text = attempt_text
                        best_score = attempt_score
                        best_label = attempt_label
                    readings.append(attempt_text)
                except Exception as e:
                    _log_ocr_exception(f"[OCR:{self.session_id}] Windows OCR attempt={attempt_label} failed", e)

            recognized_text = best_text
            if recognized_text:
                debug_log(f"recognized_text = {_text_preview(recognized_text)} (length={len(recognized_text)})")
                logging.info(
                    f"[OCR:{self.session_id}] Windows OCR selected attempt={best_label}; "
                    f"chars={len(recognized_text)}, score={best_score:.1f}"
                )
            else:
                logging.warning(f"[OCR:{self.session_id}] Windows OCR returned empty result for all attempts")

            if not recognized_text and not self.use_universal and not self._is_cancelled():
                try:
                    universal_engine = _get_universal_ocr_engine()
                    if universal_engine is not None:
                        logging.info(
                            f"[OCR:{self.session_id}] Primary Windows OCR was empty; "
                            "retrying with universal/user-profile OCR engine"
                        )
                        universal_best_text = ""
                        universal_best_score = float("-inf")
                        universal_best_label = ""
                        for attempt_label, attempt_bitmap in self.attempts:
                            if self._is_cancelled():
                                logging.info(
                                    f"[OCR:{self.session_id}] Universal OCR retry interrupted before attempt={attempt_label}"
                                )
                                break
                            try:
                                started = time.perf_counter()
                                recognized = loop.run_until_complete(run_ocr_with_engine(attempt_bitmap, universal_engine))
                                elapsed_ms = (time.perf_counter() - started) * 1000.0
                                if self._is_cancelled():
                                    logging.info(
                                        f"[OCR:{self.session_id}] Universal OCR retry interrupted after attempt={attempt_label}"
                                    )
                                    break
                                attempt_text = self._extract_result_text(recognized, join_paragraphs=getattr(self, 'join_paragraphs', False))
                                attempt_score = _score_recognized_text(attempt_text)
                                logging.info(
                                    f"[OCR:{self.session_id}] Universal Windows OCR attempt={attempt_label}; "
                                    f"elapsed_ms={elapsed_ms:.1f}, text_len={len(attempt_text)}, "
                                    f"score={attempt_score:.1f}, preview={_text_preview(attempt_text)}"
                                )
                                if attempt_text and attempt_score > universal_best_score:
                                    universal_best_text = attempt_text
                                    universal_best_score = attempt_score
                                    universal_best_label = attempt_label
                            except Exception as e:
                                _log_ocr_exception(
                                    f"[OCR:{self.session_id}] Universal Windows OCR attempt={attempt_label} failed", e
                                )
                        if universal_best_text:
                            recognized_text = universal_best_text
                            logging.info(
                                f"[OCR:{self.session_id}] Universal Windows OCR selected attempt={universal_best_label}; "
                                f"chars={len(recognized_text)}, score={universal_best_score:.1f}"
                            )
                except Exception as e:
                    _log_ocr_exception(f"[OCR:{self.session_id}] Universal Windows OCR retry failed", e)

            if (
                not recognized_text
                and self.tesseract_fallback_enabled
                and self.fallback_pil_variants
                and self.tesseract_cmd
                and not self._is_cancelled()
            ):
                self.tesseract_fallback_attempted = True
                tess_lang = tesseract_language_code(self.language_code)
                logging.info(
                    f"[OCR:{self.session_id}] Windows OCR empty; running Tesseract fallback in OCR worker; "
                    f"lang={tess_lang}, variants={[label for label, _image in self.fallback_pil_variants]}"
                )
                recognized_text = _recognize_tesseract_variants_with_cmd(
                    self.fallback_pil_variants,
                    self.tesseract_cmd,
                    tess_lang,
                    "windows-empty-fallback",
                    self.session_id,
                    status_callback=self.status_update.emit,
                    cancel_check=self._is_cancelled,
                    join_paragraphs=getattr(self, 'join_paragraphs', False),
                ) or ""

        except Exception as e:
            _log_ocr_exception(f"[OCR:{self.session_id}] OCRWorker failed", e)
            recognized_text = ""
        finally:
            try:
                if loop is not None:
                    loop.close()
            except Exception:
                pass

        if self._is_cancelled():
            logging.info(f"[OCR:{self.session_id}] OCR worker result suppressed after interruption")
            return
        debug_log(f"Emitting result: {_text_preview(recognized_text)} (len={len(recognized_text)})")
        self.result_ready.emit(recognized_text)

def _rapid_word_text(patch, cancel, *, reuse_only=False):
    if not _isolated_rapidocr_enabled():
        if reuse_only:
            return None
        from arabic_word import rapid_word_items
        engine = _get_rapidocr_engine('ar')
        if engine is not None and not cancel():
            return ocr_text_from_items(rapid_word_items(engine, patch))
        return None

    # An older external adapter cannot implement the recognition-only probe.
    from component_runtime import managed_runtime, source_ocr_adapter_command
    runtime = managed_runtime('rapidocr')
    if runtime and not source_ocr_adapter_command(runtime):
        from component_runtime import smart_ocr_adapter_command
        if not (_smart_ocr_enabled() and reuse_only and smart_ocr_adapter_command(runtime)):
            return None
    response = _call_native_ocr_worker(
        {"action": "recognize", "engine": "rapidocr", "root_dir": _rapidocr_local_root(),
         "language_codes": [], "language_code": "ar", "allow_download": False, "arabic_word": True},
        pil_variants=[("word", patch)], cancel_check=cancel,
        **({'reuse_only': True} if reuse_only else {}))
    for result in response.get('results') or []:
        if result.get("word_mode") is True and not result.get("error"):
            return result.get("text")
    return None


def _selection_features(worker, image):
    if (not _SCREEN_READER or image is None or worker._is_cancelled()
            or getattr(worker, 'language_code', '') not in _SCREEN_LANGUAGES
            or not getattr(worker, 'join_paragraphs', False)):
        return None
    try:
        from screen_reader import analyze
        return analyze(image)
    except Exception as exc:
        logging.debug("Selection analysis skipped (%s)", type(exc).__name__)
        return None


def _rapid_selection(worker, image):
    worker._ar_initial = None
    features = _selection_features(worker, image)
    if getattr(worker, 'language_code', '') == 'ko':
        worker._ko_features = features
    if worker._is_cancelled():
        return None, None
    try:
        from component_runtime import managed_runtime, source_ocr_adapter_command
        from screen_reader import rapid_consensus, edge_line, edge_text, faded_row, russian_alternative
        if features is None:
            if not _SCREEN_READER or not getattr(worker, 'join_paragraphs', False):
                return None, None
            height = edge_line(image, worker.language_code)
            if not height:
                return None, None
        if worker.language_code != "ar" and faded_row(image.convert("L")):
            return None, None
        if not _isolated_rapidocr_enabled():
            return None, None
        runtime = managed_runtime('rapidocr')
        if runtime and not source_ocr_adapter_command(runtime):
            return None, None
        response = _call_native_ocr_worker(
            {"action": "recognize", "engine": "rapidocr", "root_dir": _rapidocr_local_root(),
             "language_codes": [], "language_code": worker.language_code, "allow_download": False,
             "screen_line": True, "local_views": True},
            pil_variants=[('colour', image)], cancel_check=worker._is_cancelled)
        rows = response.get("results")
        if features is None:
            if (isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], dict)
                    and rows[0].get('edge_line') is True and not worker._is_cancelled()):
                answer = edge_text(rows[0], worker.language_code, image.size, height)
                if answer:
                    worker.screen_route = 'edge'
                    return answer, None
            return None, None
        answer, proposal = rapid_consensus(rows, worker.language_code, features)
        if worker.language_code == 'ko' and not answer:
            from screen_reader import korean_line
            answer = korean_line(rows, features)
        if worker.language_code == 'ru' and not answer:
            worker._script_read = russian_alternative(rows, features)
        if worker.language_code == "ar" and not answer and not worker._is_cancelled():
            worker._ar_initial = rows
        if answer and len(rows) == 1:
            worker.screen_route = 'compact' if rows[0].get('compact') is True else 'original'
        return answer, proposal
    except Exception as exc:
        logging.debug("Selection check unavailable (%s)", type(exc).__name__)
        return None, None


def _arabic_screen_line(worker, image):
    if (not _ARABIC_SCREEN_CHECK or image is None or worker._is_cancelled()
            or getattr(worker, 'language_code', '') != 'ar'
            or not getattr(worker, 'join_paragraphs', False)):
        return None
    try:
        from arabic_screen import screen_line
        return screen_line(image)
    except Exception as exc:
        logging.debug("Arabic line check unavailable (%s)", type(exc).__name__)
        return None


def _rapid_screen_read(worker, image):
    """Run only line reads that can change the final answer."""
    gray = _arabic_screen_line(worker, image)
    if gray is None or gray.width > 5 * gray.height or worker._is_cancelled():
        return None, None
    try:
        from arabic_screen import plan_rapid
        from component_runtime import managed_runtime, source_ocr_adapter_command
        if not _isolated_rapidocr_enabled():
            return None, None
        runtime = managed_runtime('rapidocr')
        if runtime and not source_ocr_adapter_command(runtime):
            return None, None
        initial = getattr(worker, '_ar_initial', None)

        def probe(views):
            # The screen and Arabic line readers share the same detector-free
            # call. Reuse its first result only for the identical RGB input.
            reuse = (isinstance(initial, list) and len(initial) == 3
                     and isinstance(initial[0], dict)
                     and initial[0].get('can_reuse_colour') is True
                     and initial[0].get('label') == 'colour'
                     and initial[0].get('screen_line') is True
                     and not initial[0].get('error')
                     and image.mode in ('RGB', 'RGBA') and image.convert('RGB') == views[0][1])
            response = _call_native_ocr_worker(
                {"action": "recognize", "engine": "rapidocr", "root_dir": _rapidocr_local_root(),
                 "language_codes": [], "language_code": "ar", "allow_download": False,
                 "arabic_line": True, "reuse_colour": reuse},
                pil_variants=views[1:] if reuse else views, cancel_check=worker._is_cancelled)
            rest = response.get("results") or ()
            if reuse:
                return [dict(initial[0], line_mode=True), *rest]
            return rest

        return plan_rapid(image, gray, probe, worker._is_cancelled,
                          initial=initial)
    except Exception as exc:
        logging.debug("RapidOCR line check unavailable (%s)", type(exc).__name__)
    return None, None


def _try_band(worker, engine, image):
    """A rejected result must not replace normal area recognition or its errors."""
    try:
        east = worker.language_code in ('ja', 'zh', 'ko')
        areas = _eligible_band(worker, image, multiple=east or engine == 'rapidocr')
        if (not areas and _BAND_READER and engine == 'rapidocr' and image is not None
                and getattr(worker, 'join_paragraphs', False) and not worker._is_cancelled()):
            from ocr_line_mode import SUPPORTED
            from ocr_line_geometry import _classify, bands
            if worker.language_code in SUPPORTED:
                areas = bands(image, shift=True)
            if not areas and worker.language_code == 'ar':
                from ocr_line_joined import joined
                if _classify(image) in ('multiple', 'spike') and joined(image):
                    areas = [(0, 0, *image.size)]
        if not areas:
            return None
        if engine == 'rapidocr' and len(areas) == 1:
            from ocr_line_symbols import repeating_shapes
            if repeating_shapes(image):
                return None
        cancel = worker._is_cancelled
        code = worker.language_code
        if engine == 'tesseract':
            from component_runtime import tesseract_generation, tesseract_lease
            command = worker.tess_cmd
            if not tesseract_generation(command):
                return None
            lang = tesseract_language_code(code)
            directory = _configure_installed_tesseract_data(command, lang)
            if not directory or cancel():
                return None
            with tesseract_lease(command), _tesseract_model_scope(directory, command, cancel):
                if east:
                    from ocr_line_tesseract import east_asian_rows
                    text = east_asian_rows(image, code, command, directory, lang, cancel, areas, worker=worker)
                else:
                    from ocr_line_tesseract import read_line
                    text = read_line(image, code, command, directory, lang, cancel, worker=worker)
        else:
            if not _isolated_rapidocr_enabled():
                return None
            # Resolve the current generation only once, inside the worker request.
            # If it is busy, reserve the one-shot process for the normal page path.
            from ocr_line_mode import accept_rows
            patches = [(f'band-{i}', image.crop(area) if len(areas) > 1 else image)
                       for i, area in enumerate(areas)]
            response = _call_native_ocr_worker(
                {"action": "recognize", "engine": "rapidocr", "root_dir": _rapidocr_unmanaged_root(),
                 "language_codes": [], "language_code": code, "allow_download": False,
                 "screen_line": True, "band_version": 2},
                pil_variants=patches, cancel_check=cancel, resident_only=True)
            result = response.get("results") or []
            text = accept_rows(result, patches, areas)
            if text:
                from ocr_line_mode import validation_text
                candidate = _make_auto_ocr_candidate(
                    validation_text(text, code), engine="rapidocr", language_code=code,
                    confidence=min(row["confidence"] for row in result), boxes_count=len(result))
                if candidate.reject_reason:
                    return None
        if not isinstance(text, str) or not text.strip() or cancel():
            return None
        worker.screen_route = 'band'
        return text
    except Exception as exc:
        logging.debug("Local line view unavailable (%s)", type(exc).__name__)
        return None


def _confirmed_area_word(worker, engine):
    """Optional one-word read. Any doubt or unsupported engine uses the ordinary pipeline."""
    image = getattr(worker, 'word_image', None)
    if image is None:
        return None
    worker.word_image = None
    cancel = worker._is_cancelled
    if getattr(worker, 'language_code', '') != 'ar' or cancel():
        return None
    try:
        from arabic_word import word_crop
        patch = word_crop(image, rapid=engine == 'rapidocr')
        if patch is None or cancel():
            return None
        if engine == 'tesseract':
            data_dir = _configure_installed_tesseract_data(worker.tess_cmd, 'ara')
            if not data_dir or cancel():
                return None
            # One word has no paragraph breaks. Keep the same TSV decoding for both modes.
            text = _run_tesseract_ocr_image_with_cmd(
                patch, worker.tess_cmd, 'ara', worker.context, worker.session_id,
                cancel_check=cancel, join_paragraphs=True, data_dir=data_dir, single_word=True)
        elif engine == 'rapidocr':
            text = _rapid_word_text(patch, cancel)
        else:
            return None
        if text and not cancel():
            from arabic_pixel_check import confirmed_word
            return confirmed_word(image, text, cancel)
    except Exception as exc:
        logging.debug("Arabic word check unavailable (%s)", type(exc).__name__)
    return None


def _review_arabic_line(image, text, cancelled, *, rapid):
    """Check a full local reading once. Leave ambiguous pixels and timings alone."""
    if image is None or not isinstance(text, str) or len(text) > 120 or cancelled():
        return text
    try:
        # The two engines confuse different numeral systems. Never chain
        # omission repair and clock verification on the same reading.
        if any(c.isdecimal() for c in text):
            if rapid:
                from smart_ocr_indic import inspect_field
                return inspect_field(image, text)
            if any('0' <= c <= '9' for c in text):
                from smart_ocr_clock import inspect_clock
                return inspect_clock(image, text, cancelled)
            return text
        from smart_ocr_vowels import inspect_vowels
        checked = inspect_vowels(image, text, cancelled)
        if checked != text or cancelled() or image.width > 235:
            return checked
        from smart_ocr_word import recover

        def read(patch, cancel):
            return _rapid_word_text(patch, cancel, reuse_only=True)

        return recover(image, text, read if rapid else None, cancelled)
    except Exception as exc:
        logging.debug("Arabic field review unavailable (%s)", type(exc).__name__)
        return text


def _try_smart_line(worker):
    original = getattr(worker, 'smart_image', None)
    if original is None:
        return False
    worker.smart_image = None
    if worker.language_code == 'ar' and worker.context == 'primary':
        # The fast readers can agree on the same missing Arabic-Indic digit.
        # Always run the full selected engine first. Keep the unfiltered
        # pixels for the final local check. Do not retain them after the read.
        if not worker._is_cancelled():
            if isinstance(worker, TesseractOCRWorker):
                worker._vowel_crop = original
            elif type(worker) is RapidOCRWorker:
                worker._numeric_crop = original
        return False
    try:
        from smart_ocr_runtime import try_smart
        return try_smart(worker, original)
    except Exception as error:
        logging.debug('Local OCR preview unavailable (%s)', type(error).__name__)
        return worker._is_cancelled()


class TesseractOCRWorker(QtCore.QThread):
    result_ready = QtCore.pyqtSignal(str)
    status_update = QtCore.pyqtSignal(str)

    def __init__(self, pil_variants, language_code, tess_cmd, context, session_id, parent=None):
        super().__init__(parent)
        self.pil_variants = list(pil_variants or [])
        self.language_code = language_code
        self.tess_cmd = tess_cmd
        self.context = context
        self.session_id = session_id
        self.cancel_requested = False
        self.failure_reason = None

    def cancel(self):
        self.cancel_requested = True
        self.requestInterruption()

    def _is_cancelled(self):
        return self.cancel_requested or self.isInterruptionRequested()

    def run(self):
        if _smart_ocr_enabled() and _try_smart_line(self):
            return
        logging.info(
            f"[OCR:{self.session_id}] TesseractOCRWorker started; context={self.context}, "
            f"language={self.language_code}, variants={[label for label, _image in self.pil_variants]}"
        )
        text = ""
        marks_token = None
        if (_BAND_READER and getattr(self, 'band_image', None) is not None
                and self.language_code in ('ar', 'fa') and getattr(self, 'join_paragraphs', False)):
            marks_token = _RANK_ATTACHED_MARKS.set(True)
        try:
            if not self.tess_cmd:
                logging.error(f"[OCR:{self.session_id}] Tesseract worker has no executable path")
            elif _uniform_band(self):
                self.band_image = None
            elif not self.pil_variants and not (_BAND_READER and getattr(self, 'band_image', None) is not None):
                logging.error(f"[OCR:{self.session_id}] Tesseract worker has no image variants")
            else:
                tess_lang = tesseract_language_code(self.language_code)
                band = getattr(self, 'band_image', None) if _BAND_READER else None
                if band is not None:
                    self.band_image = None
                    image = band
                    self.line_dispute = None
                    confirmed = _try_band(self, 'tesseract', image)
                else:
                    image = getattr(self, 'word_image', None)
                    confirmed = _confirmed_area_word(self, 'tesseract')
                if not confirmed and not self.pil_variants and not self._is_cancelled():
                    self.pil_variants = [(k, frame.convert("L")) for k, frame in _area_variants(
                        image, self.session_id)]
                options = {}
                if getattr(self, 'batch_area', False):
                    options['batch_area'] = True
                elif band is not None and getattr(self, 'join_paragraphs', False):
                    from ocr_line_mode import SUPPORTED
                    if self.language_code in SUPPORTED:
                        options['batch_area'] = True
                elif band is None and image is not None and self.language_code == 'ar':
                    options['batch_word'] = True
                if not confirmed and image is not None and _SCREEN_READER:
                    self.line_features = _selection_features(self, image)
                    if self.line_features is not None:
                        options['screen_worker'] = self
                if not confirmed and image is not None and _ARABIC_SCREEN_CHECK:
                    options["screen_line"] = _arabic_screen_line(self, image)
                text = confirmed or _recognize_tesseract_variants_with_cmd(
                    self.pil_variants,
                    self.tess_cmd,
                    tess_lang,
                    self.context,
                    self.session_id,
                    status_callback=self.status_update.emit,
                    cancel_check=self._is_cancelled,
                    join_paragraphs=getattr(self, 'join_paragraphs', False),
                    **options,
                ) or ""
                if band is not None and self.line_dispute and not self._is_cancelled():
                    from ocr_line_guard import adjudicate
                    text = adjudicate(self.line_dispute, text)
                    self.screen_route = 'adjudicate'
                if text and options.get('screen_worker') is not None and not self._is_cancelled():
                    from screen_reader import recover_spacing
                    text = recover_spacing(text, self.language_code, self.line_features)
                if self.language_code in {"universal", "auto"} and text:
                    candidate = _make_auto_ocr_candidate(
                        text,
                        engine="tesseract",
                        language_code="universal",
                        image_label=self.context,
                    )
                    selected, reason = _select_best_auto_ocr_candidate(
                        [candidate],
                        session_id=self.session_id,
                        context=f"Tesseract AUTO {self.context}",
                    )
                    if selected is None:
                        self.failure_reason = "auto_low_confidence_or_empty"
                        logging.info(
                            f"[OCR:{self.session_id}] Tesseract AUTO result rejected; "
                            f"reason={reason}, preview={_text_preview(text)}"
                        )
                        text = ""
                    else:
                        text = selected.text
        except Exception as e:
            self.failure_reason = "tesseract_error"
            _log_ocr_exception(f"[OCR:{self.session_id}] TesseractOCRWorker failed", e)
        finally:
            if marks_token is not None:
                _RANK_ATTACHED_MARKS.reset(marks_token)
            self.line_features = None
            vowel_crop = getattr(self, '_vowel_crop', None)
            self._vowel_crop = None

        if vowel_crop is not None:
            text = _review_arabic_line(vowel_crop, text, self._is_cancelled, rapid=False)
        if self._is_cancelled():
            logging.info(f"[OCR:{self.session_id}] Tesseract worker result suppressed after interruption")
            return
        logging.info(
            f"[OCR:{self.session_id}] TesseractOCRWorker finished; "
            f"text_len={len(text or '')}, preview={_text_preview(text)}"
        )
        self.result_ready.emit(text)


def _area_variants(pil_image, session_id, keep_diagnostics=False):
    from PIL import Image, ImageEnhance, ImageOps, ImageStat
    # --- 1. Определяем тёмный/светлый фон ---
    raw_pil_for_ocr = pil_image.convert('L')
    stat = ImageStat.Stat(raw_pil_for_ocr)
    mean_brightness = stat.mean[0]
    is_dark_bg = mean_brightness < 128
    logging.info(
        f"[OCR:{session_id}] Raw image stats: size={pil_image.width}x{pil_image.height}, "
        f"mean={mean_brightness:.1f}, extrema={stat.extrema[0]}, mode={pil_image.mode}, dark_bg={is_dark_bg}"
    )

    # --- 2. Если тёмный фон — инвертируем для OCR (чёрный текст на белом) ---
    if is_dark_bg:
        pil_image = ImageOps.invert(pil_image.convert('RGB')).convert('L')
        logging.info(f"[OCR:{session_id}] Dark background detected (mean={mean_brightness:.0f}), inverted")
    else:
        pil_image = raw_pil_for_ocr

    pil_image = ImageOps.autocontrast(pil_image, cutoff=1)

    # --- 4. Умное масштабирование на основе высоты изображения ---
    # Windows OCR лучше всего работает при высоте текста ~35-50px
    # Используем высоту выделения как основной ориентир
    height = pil_image.height

    if height < 20:
        scale_factor = 6.0
    elif height < 40:
        scale_factor = 4.0
    elif height < 80:
        scale_factor = 3.0
    elif height < 150:
        scale_factor = 2.0
    elif height < 300:
        scale_factor = 1.5
    else:
        scale_factor = 1.0

    if scale_factor > 1.0:
        new_w = int(pil_image.width * scale_factor)
        new_h = int(pil_image.height * scale_factor)
        pil_image = pil_image.resize((new_w, new_h), Image.LANCZOS)
        logging.info(f"[OCR:{session_id}] Scaled {scale_factor:.1f}x -> {new_w}x{new_h}")

    # --- 5. Умное улучшение контраста (адаптивное) ---
    stat = ImageStat.Stat(pil_image)
    stddev = stat.stddev[0]  # стандартное отклонение яркости

    if stddev < 30:
        # Низкоконтрастное изображение — нужно больше усиления
        contrast_factor = 2.5
    elif stddev < 60:
        contrast_factor = 1.8
    else:
        contrast_factor = 1.3  # Уже контрастное — не портим
    logging.info(
        f"[OCR:{session_id}] Preprocess contrast stats: stddev={stddev:.1f}, "
        f"contrast_factor={contrast_factor:.2f}, source_height={height}"
    )

    enhancer = ImageEnhance.Contrast(pil_image)
    pil_image = enhancer.enhance(contrast_factor)

    # --- 6. Лёгкое повышение резкости (не агрессивное) ---
    enhancer = ImageEnhance.Sharpness(pil_image)
    pil_image = enhancer.enhance(1.5)

    def edge_mean_luminance(image):
        probe = image if image.mode == 'L' else image.convert('L')
        w, h = probe.size
        band = max(1, min(w, h, max(2, min(w, h) // 18)))
        crops = [
            probe.crop((0, 0, w, band)),
            probe.crop((0, max(0, h - band), w, h)),
            probe.crop((0, 0, band, h)),
            probe.crop((max(0, w - band), 0, w, h)),
        ]
        values = [ImageStat.Stat(crop).mean[0] for crop in crops if crop.size[0] > 0 and crop.size[1] > 0]
        return sum(values) / len(values) if values else ImageStat.Stat(probe).mean[0]

    def add_ocr_border_and_normalize(image, label):
        # OCR стабильнее, когда фон по краям светлый, а текст темный.
        normalized = image if image.mode == 'L' else image.convert('L')
        edge_mean = edge_mean_luminance(normalized)
        overall_mean = ImageStat.Stat(normalized).mean[0]
        if edge_mean < 128:
            normalized = ImageOps.invert(normalized)
            logging.info(
                f"[OCR:{session_id}] Polarity normalized for {label}: inverted "
                f"(edge_mean={edge_mean:.1f}, overall_mean={overall_mean:.1f})"
            )
            edge_mean = edge_mean_luminance(normalized)
        else:
            logging.info(
                f"[OCR:{session_id}] Polarity kept for {label}: "
                f"edge_mean={edge_mean:.1f}, overall_mean={overall_mean:.1f}"
            )
        border_fill = 255 if edge_mean >= 128 else 0
        border_size = min(32, max(10, int(normalized.height * 0.08)))
        normalized = ImageOps.expand(normalized, border=border_size, fill=border_fill)
        logging.info(
            f"[OCR:{session_id}] Preprocessed variant {label}: {normalized.width}x{normalized.height}; "
            f"border_fill={border_fill}, border_size={border_size}, "
            f"extrema={ImageStat.Stat(normalized).extrema[0]}"
        )
        if keep_diagnostics:
            _save_pil_debug(normalized, session_id, f"preprocessed_{label}")
        return normalized

    # --- 7. Создаем несколько OCR-вариантов вместо одной рискованной обработки ---
    raw_soft_pil = add_ocr_border_and_normalize(raw_pil_for_ocr, "raw")
    enhanced_pil = add_ocr_border_and_normalize(pil_image, "enhanced")
    ocr_pil_variants = [("raw", raw_soft_pil), ("enhanced", enhanced_pil)]

    if height < 120:
        binary_pil = pil_image.copy()
        try:
            import numpy as np
            arr = np.array(binary_pil)
            hist, _ = np.histogram(arr.ravel(), bins=256, range=(0, 256))
            total = arr.size
            sum_total = np.dot(np.arange(256), hist)
            sum_bg, weight_bg, max_var, threshold = 0.0, 0, 0.0, 128
            for t in range(256):
                weight_bg += hist[t]
                if weight_bg == 0:
                    continue
                weight_fg = total - weight_bg
                if weight_fg == 0:
                    break
                sum_bg += t * hist[t]
                mean_bg = sum_bg / weight_bg
                mean_fg = (sum_total - sum_bg) / weight_fg
                var_between = weight_bg * weight_fg * (mean_bg - mean_fg) ** 2
                if var_between > max_var:
                    max_var = var_between
                    threshold = t
            binary_pil = binary_pil.point(lambda x: 255 if x > threshold else 0, 'L')
            logging.info(f"[OCR:{session_id}] Otsu binarization for binary variant: threshold={threshold}")
        except ImportError:
            binary_pil = binary_pil.point(lambda x: 255 if x > 128 else 0, 'L')
            logging.info(f"[OCR:{session_id}] Numpy unavailable; binary variant threshold=128")
        binary_pil = add_ocr_border_and_normalize(binary_pil, "binary")
        ocr_pil_variants.append(("binary", binary_pil))
    return ocr_pil_variants


class RapidOCRWorker(QtCore.QThread):
    result_ready = QtCore.pyqtSignal(str)
    status_update = QtCore.pyqtSignal(str)

    def __init__(self, pil_variants, context, session_id, parent=None):
        super().__init__(parent)
        self._defer_page = pil_variants is None
        self.pil_variants = list(pil_variants or [])
        self.context = context
        self.session_id = session_id
        self.cancel_requested = False
        self.failure_reason = None

    def cancel(self):
        self.cancel_requested = True
        self.requestInterruption()

    def _is_cancelled(self):
        return self.cancel_requested or self.isInterruptionRequested()

    def run(self):
        if _smart_ocr_enabled() and _try_smart_line(self):
            return
        if _uniform_band(self):
            self._numeric_crop = None
            self.band_image = None
            if not self._is_cancelled():
                self.result_ready.emit("")
            return
        if ((_SCREEN_READER and getattr(self, 'word_image', None) is not None)
                or (_BAND_READER and getattr(self, 'band_image', None) is not None)):
            from native_worker_client import OCR_CLIENT
            with OCR_CLIENT.selection():
                return self._run_capture()
        return self._run_capture()

    def _run_capture(self):
        logging.info(
            f"[OCR:{self.session_id}] RapidOCRWorker started; context={self.context}, "
            f"variants={[label for label, _image in self.pil_variants]}"
        )
        text = ""
        try:
            pending = (getattr(self, 'word_image', None) is not None
                       or (_BAND_READER and getattr(self, 'band_image', None) is not None))
            if not self.pil_variants and not (self._defer_page and pending):
                self.failure_reason = "rapidocr_empty"
                logging.error(f"[OCR:{self.session_id}] RapidOCR worker has no image variants")
            else:
                band = getattr(self, 'band_image', None) if _BAND_READER else None
                if band is not None:
                    self.band_image = None
                    image = band
                    text = _try_band(self, 'rapidocr', image)
                else:
                    image = getattr(self, 'word_image', None)
                    text = _confirmed_area_word(self, 'rapidocr')
                self._script_read = None
                recover = proposal = None
                if not text and image is not None and _SCREEN_READER:
                    text, proposal = _rapid_selection(self, image)
                    if text and getattr(self, 'screen_route', '') not in ('original', 'compact', 'edge'):
                        self.screen_route = 'line'
                if not text and image is not None and _ARABIC_SCREEN_CHECK:
                    try:
                        text, recover = _rapid_screen_read(self, image)
                    finally:
                        self._ar_initial = None
                if not text and not self._is_cancelled():
                    if self._defer_page:
                        # Keep the captured pixels local to this invocation.
                        self.pil_variants = [(k, im.convert('RGB'))
                                             for k, im in _area_variants(image, self.session_id)]
                        if self._is_cancelled():
                            return
                    # A different ranking rule must never turn a valid line into a page retry.
                    token = None
                    if (band is not None and self.language_code in ('ar', 'fa')
                            and getattr(self, 'join_paragraphs', False)):
                        token = _RANK_ATTACHED_MARKS.set(True)
                    try:
                        text, failure_reason = _recognize_rapidocr_variants(
                            self.pil_variants,
                            self.context,
                            self.session_id,
                            cancel_check=self._is_cancelled,
                            join_paragraphs=getattr(self, 'join_paragraphs', False),
                            language_code=getattr(self, 'language_code', 'en'),
                            **({"review_boxes": True} if getattr(self, '_numeric_crop', None) is not None else {}),
                        )
                    finally:
                        if token is not None:
                            _RANK_ATTACHED_MARKS.reset(token)
                    if recover and not self._is_cancelled():
                        try:
                            updated = recover(text)
                        except Exception as exc:
                            logging.debug("RapidOCR rescue unavailable (%s)", type(exc).__name__)
                        else:
                            if updated != text:
                                text = updated
                                failure_reason = None
                    if self._script_read and not failure_reason and not self._is_cancelled():
                        from screen_reader import matches_mixed_script
                        if matches_mixed_script(text, self._script_read):
                            text = self._script_read
                            self.screen_route = 'script'
                    if proposal and not self._is_cancelled():
                        from screen_reader import rescue_fragment
                        if rescue_fragment(text, failure_reason, proposal, self.language_code):
                            text, failure_reason = proposal, None
                            self.screen_route = 'rescue'
                    self.failure_reason = failure_reason or None
                features = getattr(self, '_ko_features', None)
                if text and features is not None and not self._is_cancelled():
                    try:
                        from korean_spacing import add_korean_spaces
                        text = add_korean_spaces(text, 'ko', features)
                    except Exception as exc:
                        logging.debug("Korean space check unavailable (%s)", type(exc).__name__)
                if (band is not None and text and self.language_code == 'ar'
                        and getattr(self, 'join_paragraphs', False) and not self._is_cancelled()):
                    try:
                        from ocr_line_vowels import verify_display
                        text = verify_display(band, text, cancel=self._is_cancelled,
                                              allow_stems=os.environ.get("CLICKNTRANSLATE_OCR_STEMS") == "1")
                    except Exception as exc:
                        logging.debug("Arabic verification unavailable (%s)", type(exc).__name__)
        except Exception as e:
            self.failure_reason = "rapidocr_error"
            _log_ocr_exception(f"[OCR:{self.session_id}] RapidOCRWorker failed", e)

        finally:
            self._ko_features = None
            numeric_crop = getattr(self, '_numeric_crop', None)
            self._numeric_crop = None

        if numeric_crop is not None and self.failure_reason not in {
                "rapidocr_error", "rapidocr_unavailable", "rapidocr_empty"}:
            reviewed = _review_arabic_line(numeric_crop, text, self._is_cancelled, rapid=True)
            if reviewed and reviewed != text and not self._is_cancelled():
                # A verified recovery supersedes the first pass's rejection.
                text, self.failure_reason = reviewed, None
        if self._is_cancelled():
            logging.info(f"[OCR:{self.session_id}] RapidOCR worker result suppressed after interruption")
            return
        logging.info(
            f"[OCR:{self.session_id}] RapidOCRWorker finished; "
            f"text_len={len(text or '')}, failure={self.failure_reason or '-'}, preview={_text_preview(text)}"
        )
        self.result_ready.emit(text)


class AppleVisionOCRWorker(RapidOCRWorker):
    def __init__(self, pil_variants, language_code, context, session_id, parent=None):
        super().__init__(pil_variants, context, session_id, parent)
        self.language_code = language_code

    def run(self):
        text = ""
        try:
            from macos_ocr import recognize_image
            candidates = []
            for label, image in self.pil_variants[:2]:
                if self._is_cancelled():
                    return
                items = recognize_image(image, self.language_code, cancel_check=self._is_cancelled)
                if self._is_cancelled():
                    return
                confidence = sum(item[2] for item in items) / len(items) if items else 0.0
                candidates.append(_make_auto_ocr_candidate(
                    ocr_text_from_items(items, join_paragraphs=getattr(self, 'join_paragraphs', False)), engine="apple vision",
                    language_code=self.language_code, image_label=label,
                    confidence=confidence, boxes_count=len(items)))
            selected, reason = _select_best_auto_ocr_candidate(
                candidates, session_id=self.session_id, context="Apple Vision")
            text = selected.text if selected else ""
            self.failure_reason = None if text else reason or "apple_vision_empty"
        except Exception as error:
            self.failure_reason = "apple_vision_error"
            _log_ocr_exception("Apple Vision recognition failed", error)
        if not self._is_cancelled():
            self.result_ready.emit(text)


class EasyOCRWorker(QtCore.QThread):
    result_ready = QtCore.pyqtSignal(str)
    status_update = QtCore.pyqtSignal(str)

    def __init__(self, pil_variants, language_code, context, session_id, parent=None):
        super().__init__(parent)
        self.pil_variants = list(pil_variants or [])
        self.language_code = language_code
        self.context = context
        self.session_id = session_id
        self.cancel_requested = False
        self.failure_reason = None

    def cancel(self):
        self.cancel_requested = True
        self.requestInterruption()

    def _is_cancelled(self):
        return self.cancel_requested or self.isInterruptionRequested()

    def run(self):
        logging.info(
            f"[OCR:{self.session_id}] EasyOCRWorker started; context={self.context}, "
            f"language={self.language_code}, easyocr_languages={easyocr_language_codes(self.language_code)}, "
            f"variants={[label for label, _image in self.pil_variants]}"
        )
        text = ""
        try:
            if not self.pil_variants:
                self.failure_reason = "easyocr_empty"
                logging.error(f"[OCR:{self.session_id}] EasyOCR worker has no image variants")
            else:
                text, failure_reason = _recognize_easyocr_variants(
                    self.pil_variants,
                    self.language_code,
                    self.context,
                    self.session_id,
                    status_callback=self.status_update.emit,
                    cancel_check=self._is_cancelled,
                    join_paragraphs=getattr(self, 'join_paragraphs', False),
                )
                self.failure_reason = failure_reason or None
        except Exception as e:
            self.failure_reason = "easyocr_error"
            _log_ocr_exception(f"[OCR:{self.session_id}] EasyOCRWorker failed", e)

        if self._is_cancelled():
            logging.info(f"[OCR:{self.session_id}] EasyOCR worker result suppressed after interruption")
            return
        logging.info(
            f"[OCR:{self.session_id}] EasyOCRWorker finished; "
            f"text_len={len(text or '')}, failure={self.failure_reason or '-'}, preview={_text_preview(text)}"
        )
        self.result_ready.emit(text)


_AREA_TRANSLATION_PENDING = object()
_running_capture_workers = set()


def _launch_capture_worker(worker):
    """Keep the native thread alive independently of a dismissed overlay."""
    if isinstance(worker, QtCore.QThread):
        ref = weakref.ref(worker)
        worker.finished.connect(lambda: _running_capture_workers.discard(ref()))
        _running_capture_workers.add(worker)
    worker.finished.connect(worker.deleteLater)
    try:
        worker.start()
    except Exception:
        _running_capture_workers.discard(worker)
        worker.deleteLater()
        raise


def _launch_area_worker(owner, session_id, *, api=False, status=False):
    worker = owner.ocr_worker
    owner._ocr_worker_session_id = session_id
    if status:
        worker.status_update.connect(owner._set_ocr_status_text)
    result = owner._handle_api_ocr_result if api else owner.handle_ocr_result
    worker.result_ready.connect(functools.partial(result, session_id=session_id))
    if api:
        worker.failed.connect(functools.partial(owner._handle_api_ocr_error, session_id=session_id))
    if isinstance(worker, QtCore.QThread):
        worker.finished.connect(owner._release_area_worker)
    worker.join_paragraphs = owner.mode == 'translate' and get_cached_ocr_config().get('ocr_join_paragraphs', True) is True
    _launch_capture_worker(worker)


class _AreaTranslationJob(QtCore.QObject):
    """Run a captured paragraph off the GUI thread; cancellation never waits."""

    completed = QtCore.pyqtSignal(object, object, object)

    def __init__(self, parent, text, source_code, target_code, engine, session_id, *, request_config=None):
        super().__init__(parent)
        self.text = text
        self.source_code = source_code
        self.target_code = target_code
        self.engine = engine
        self.request_config = request_config
        self.session_id = session_id
        self.cancelled = threading.Event()
        cancel_event = self.cancelled
        parent.destroyed.connect(lambda *_args: cancel_event.set())

    def start(self):
        def run():
            try:
                from translater import translate_text
                translated = translate_text(
                    self.text, self.source_code, self.target_code,
                    engine=self.engine, cancel_callback=self.cancelled.is_set, request_config=self.request_config,
                )
                result, error = str(translated or ""), None
            except Exception as exc:
                result, error = "", exc
            if not self.cancelled.is_set():
                try:
                    self.completed.emit(self, result, error)
                except RuntimeError:
                    pass  # The owning overlay was deleted while the request finished.

        self._thread = threading.Thread(target=run, name="area-translation", daemon=True)
        self._thread.start()

    def cancel(self):
        self.cancelled.set()


class ScreenCaptureOverlay(QWidget):
    def __init__(self, mode="ocr", defer_show=False):
        super().__init__()
        # Устанавливаем иконку приложения
        self.setWindowIcon(_cached_qt_icon("icons/icon.ico"))

        self.mode = mode
        self.start_point = None
        self.end_point = None
        self.last_rect = None
        self._preview_rect = None
        self._region_gesture = None
        self._area_save_warning = False
        self._active_screen = None
        self._frozen_background = None
        self._frozen_background_rect = QtCore.QRect()
        self._updating_language_controls = False
        self._ocr_in_progress = False
        self._ignore_ocr_results = False
        self._handling_ocr_result = False
        self.ocr_worker = None
        self._ocr_worker_session_id = None
        self._ocr_status_text = ""
        self._last_ocr_raw_capture = None
        self._last_ocr_pil_variants = []
        self._last_ocr_capture_meta = {}
        # Загрузка последнего выбранного языка из конфигурации
        config = get_cached_ocr_config()
        self._freeze_screen_on_ocr = config.get("freeze_screen_on_ocr", False)
        self._dim_screen_during_ocr = bool(config.get("dim_screen_during_ocr", False))
        self._ocr_dim_strength = ocr_dim_strength(config)
        if self.mode == "translate":
            self.current_language, self.current_target_language = _configured_ocr_translate_pair(config)
        else:
            self.current_language = _normalize_app_language_code(config.get("last_ocr_language"), "ru")
            self.current_target_language = None
        self.setWindowFlags(
            QtCore.Qt.Tool |
            QtCore.Qt.FramelessWindowHint |
            QtCore.Qt.WindowStaysOnTopHint
        )
        self.setAttribute(QtCore.Qt.WA_TranslucentBackground)
        self.setAttribute(QtCore.Qt.WA_NoSystemBackground)
        self.setCursor(QtCore.Qt.CrossCursor)
        # Initial control sizing only. Each capture chooses the cursor's display.
        self.screen = QApplication.primaryScreen()
        self._grab_screen = self.screen  # сохраняем для capture
        self.setMouseTracking(True)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.setProperty('keyboardCanvas', True)
        self._session_id = _new_ocr_session_id(self.mode)
        self._selection_started_at = None
        self._move_event_count = 0
        self._last_move_log_ts = 0.0

        # Используем текущий язык (уже загружен из конфига в __init__)
        self.lang_combo = DropDownCombo(self)
        self.lang_combo.setToolTip(ocr_ui_text(config.get("interface_language", "en"), "source_language"))
        self.lang_combo.setAccessibleName(self.lang_combo.toolTip())
        self.target_lang_combo = None
        self.translate_arrow_label = None
        available_source_codes = installed_ocr_language_codes(config=config)
        missing_key = "no_installed_translation_pairs" if available_source_codes else "no_installed_languages"
        if self.mode == "translate":
            available_source_codes, pair = _capture_translation_choice(
                config, available_source_codes, self.current_language, self.current_target_language)
            self._temporary_pair = pair if pair != (self.current_language, self.current_target_language) else None
            self.current_language, self.current_target_language = pair

        if self.mode == "copy":
            for language in APP_LANGUAGES:
                if language.code not in available_source_codes:
                    continue
                self.lang_combo.addItem(
                    _cached_qt_icon(language_icon_path(language.code)),
                    language.short_label,
                    language.code,
                )
        elif self.mode == "translate":
            # В режиме translate источник и цель выбираются отдельно прямо в OCR-оверлее.
            for language in APP_LANGUAGES:
                if language.code not in available_source_codes:
                    continue
                self.lang_combo.addItem(
                    _cached_qt_icon(language_icon_path(language.code)),
                    language.short_label,
                    language.code,
                )
            self.translate_arrow_label = LanguageSwapButton(self)
            self.translate_arrow_label.setCursor(QtCore.Qt.ArrowCursor)
            self.translate_arrow_label.setToolTip(
                ocr_ui_text(config.get("interface_language", "en"), "swap_languages")
            )
            self.translate_arrow_label.setAccessibleName(self.translate_arrow_label.toolTip())
            self.translate_arrow_label.setStyleSheet(button_qss(True, selector="QToolButton", icon=True))
            self.translate_arrow_label.clicked.connect(self._swap_translate_languages)
            self.target_lang_combo = DropDownCombo(self)
            self.target_lang_combo.setToolTip(ocr_ui_text(config.get("interface_language", "en"), "target_language"))
            self.target_lang_combo.setAccessibleName(self.target_lang_combo.toolTip())
        else:
            for language in APP_LANGUAGES:
                if language.code not in available_source_codes:
                    continue
                self.lang_combo.addItem(
                    _cached_qt_icon(language_icon_path(language.code)),
                    language.short_label,
                    language.code,
                )

        # Устанавливаем индекс на основе self.current_language (сохраненного)
        if self.lang_combo.count() == 0:
            interface_language = config.get("interface_language", "en")
            self.lang_combo.addItem(ocr_ui_text(interface_language, missing_key), None)
            self.lang_combo.set_unavailable_reason(self.lang_combo.currentText())
        idx = self.lang_combo.findData(self.current_language)
        default_index = idx if idx >= 0 else 0
        self.lang_combo.setCurrentIndex(default_index)

        # CaptureLanguageCombo owns the shared compact field and language list.
        if self.target_lang_combo is not None:
            self._populate_translate_target_combo(self.current_target_language)
        if self.translate_arrow_label is not None:
            self.translate_arrow_label.setFixedSize(36, 44)
        self.lang_combo.move((self.width() - self.lang_combo.width()) // 2, 20)
        # Показываем комбобокс выбора конкретного языка.
        self.lang_combo.setVisible(True if not defer_show else False)
        if self.translate_arrow_label is not None:
            self.translate_arrow_label.setVisible(True if not defer_show else False)
        if self.target_lang_combo is not None:
            self.target_lang_combo.setVisible(True if not defer_show else False)

        # Сохраняем язык при изменении
        self.lang_combo.currentIndexChanged.connect(self.on_language_changed)
        if self.target_lang_combo is not None:
            self.target_lang_combo.currentIndexChanged.connect(self.on_language_changed)

        from capture_regions import CaptureMemoryPanel
        self.capture_toolbar = CaptureMemoryPanel(self)
        self.capture_toolbar.setObjectName('captureToolbar')
        self.capture_toolbar.setAttribute(QtCore.Qt.WA_StyledBackground)
        self.capture_toolbar.setLayoutDirection(QtCore.Qt.LeftToRight)
        self.capture_toolbar_grid = QtWidgets.QGridLayout(self.capture_toolbar)
        self.capture_languages = QtWidgets.QWidget(self.capture_toolbar)
        language_row = QtWidgets.QHBoxLayout(self.capture_languages)
        language_row.setContentsMargins(0, 0, 0, 0)
        language_row.setSpacing(6)
        for control in (self.lang_combo, self.translate_arrow_label, self.target_lang_combo):
            if control is not None:
                language_row.addWidget(control)
        self.capture_separator = QtWidgets.QFrame(self.capture_toolbar)
        self.capture_separator.setObjectName('captureSeparator')
        self.capture_separator.setFixedWidth(1)
        self.memory_panel = CaptureMemoryPanel(self.capture_toolbar)
        self.memory_panel.setCursor(QtCore.Qt.ArrowCursor)
        self.memory_panel.setObjectName('captureMemoryPanel')
        self.memory_grid = QtWidgets.QGridLayout(self.memory_panel)
        self.remember_area_checkbox = QtWidgets.QCheckBox(self.memory_panel)
        self.repeat_area_button = QtWidgets.QPushButton(self.memory_panel)
        self.repeat_area_button.setAutoDefault(False)
        self.memory_grid.addWidget(self.remember_area_checkbox, 0, 0)
        self.memory_grid.addWidget(self.repeat_area_button, 0, 1)
        self.capture_close_button = ScaledIconToolButton(self.capture_toolbar)
        self.capture_close_button.setText('×')
        self.capture_close_button.clicked.connect(self.close)
        self.memory_hint = QtWidgets.QLabel(self)
        self.memory_hint.setWordWrap(True)
        self.memory_hint.setAlignment(QtCore.Qt.AlignCenter)
        self.memory_hint.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
        self.remember_area_checkbox.toggled.connect(self._remember_area_changed)
        self.repeat_area_button.clicked.connect(self._repeat_area)
        self._refresh_memory_controls(config)
        self.capture_toolbar.hide()
        self.memory_panel.hide()
        self.memory_hint.hide()
        QApplication.instance().screenRemoved.connect(self._screen_removed)

        logging.info(f"[OCR:{self._session_id}] Screen capture overlay initialized; mode={self.mode}, defer_show={defer_show}")
        if not defer_show:
            self.show_overlay()

    def _refresh_memory_controls(self, config):
        from capture_regions import text, memory_keys, memory_controls_enabled
        locale = config.get('interface_language', 'en')
        self._memory_locale = locale
        self._capture_retry_pending = False
        enabled_key, _ = memory_keys(self.mode)
        self._area_memory_available = memory_controls_enabled(config, self.mode)
        with QtCore.QSignalBlocker(self.remember_area_checkbox):
            self.remember_area_checkbox.setChecked(self._area_memory_available and config.get(enabled_key) is True)
        self.remember_area_checkbox.setVisible(self._area_memory_available)
        self.remember_area_checkbox.setText(text(locale, 'remember'))
        self.remember_area_checkbox.setToolTip(text(locale, 'hint'))
        self.repeat_area_button.setText(text(locale, 'repeat'))
        self.repeat_area_button.setToolTip(text(locale, 'ready'))
        dark = is_dark_theme(config.get('theme', 'Темная'))
        from styled_dialogs import install_accent_controls
        from ui_scaling import desktop_control_scale
        factor = self.property('ui_effective_scale') or desktop_control_scale(self._active_screen or self.screen)
        height = self.lang_combo.height()
        self.capture_toolbar_grid.setContentsMargins(round(8*factor), round(8*factor), round(8*factor), round(8*factor))
        self.capture_toolbar_grid.setHorizontalSpacing(round(8*factor))
        self.capture_toolbar_grid.setVerticalSpacing(round(6*factor))
        self.capture_languages.layout().setSpacing(round(6*factor))
        self.memory_grid.setContentsMargins(0, 0, 0, 0)
        self.memory_grid.setSpacing(round(6*factor))
        ink, field, border, accent = ((SOFT_WHITE, '#211d29', '#544760', '#c3a5eb') if dark
                                      else ('#302638', '#faf7fd', '#c8b9d7', '#765099'))
        self.capture_toolbar.setStyleSheet(f'''
            QFrame#captureToolbar {{ background:{'#121212' if dark else '#f0edf3'};
                border:1px solid {'#584963' if dark else '#bcaacb'}; border-radius:{round(10*factor)}px; }}
            QWidget#captureMemoryPanel, QFrame#captureMemoryPanel {{background:transparent; border:0;}}
            QFrame#captureSeparator {{ background:{border}; border:0; }}
            QCheckBox {{ color:{ink}; background:{field}; border:1px solid {border};
                border-radius:{round(6*factor)}px; font-size:{round(14*factor)}px;
                spacing:{round(8*factor)}px; padding:0 {round(10*factor)}px; }}
            QCheckBox:hover, QCheckBox:checked {{ border-color:{accent}; }}
        ''')
        # The language toolbar reserves one square of the original control
        # size for Close, even if a translated caption needs a taller row.
        self.capture_close_button.setFixedSize(height, height)
        install_accent_controls(self.memory_panel, dark=dark)
        if self._area_memory_available:
            # Arabic fallback fonts can be taller than the usual language
            # selector. Keep both fields and the checkbox on the same row.
            self.remember_area_checkbox.ensurePolished()
            caption_height = self.remember_area_checkbox.sizeHint().height()
            if caption_height > height:
                height = caption_height
                self.lang_combo.setFixedHeight(height)
                if self.target_lang_combo is not None:
                    self.target_lang_combo.setFixedHeight(height)
        self.capture_separator.setFixedHeight(max(1, height-round(8*factor)))
        self.remember_area_checkbox.setFixedHeight(height)
        self.repeat_area_button.setFixedHeight(height)
        from window_appearance import scaled_stylesheet
        self.repeat_area_button.setStyleSheet(scaled_stylesheet(button_qss(dark, 'primary', compact=True), factor))
        self.capture_close_button.setStyleSheet(scaled_stylesheet(button_qss(dark, 'close', 'QToolButton', icon=True), factor))
        from dialog_text import dialog_action_text
        self._dialog_language_code = locale
        close_label = dialog_action_text(self, 'Cancel')
        self.capture_close_button.setToolTip(close_label + ' · Esc')
        self.capture_close_button.setAccessibleName(close_label)
        self.memory_hint.setStyleSheet(f'color:{SOFT_WHITE if dark else "#302837"}; background:{"#20212a" if dark else "#f1edf4"}; border-radius:4px; padding:4px; font-size:{round(12*factor)}px;')
        self.memory_hint.clear()
        self._update_memory_actions()

    def _restore_area(self, config):
        from capture_regions import memory_keys, resolve_area, screen_identity, text
        enabled_key, area_key = memory_keys(self.mode)
        self._preview_rect = None
        if self._area_memory_available and config.get(enabled_key) is True and config.get(area_key) is not None:
            rect = resolve_area(config.get(area_key), self._active_screen)
            if rect is not None:
                self._preview_rect = rect.translated(-self.geometry().topLeft())
                self._preview_screen_identity = screen_identity(self._active_screen)
                self.memory_hint.setText(text(self._memory_locale, 'ready'))
            else:
                self.memory_hint.setText(text(self._memory_locale, 'unavailable'))
        self._update_memory_actions()

    def _update_memory_actions(self):
        # A failed screenshot can be retried in this session even when the
        # user has disabled persistent region memory. Keep its error visible
        # without exposing the disabled memory checkbox or writing settings.
        controls_available = self._area_memory_available or self._capture_retry_pending
        available = controls_available and self._preview_rect is not None and not self._ocr_in_progress
        self.repeat_area_button.setVisible(available)
        self.repeat_area_button.setEnabled(available and self._region_gesture is None)
        self.memory_panel.setVisible(controls_available and not self._ocr_in_progress)
        self.memory_hint.setVisible(controls_available and bool(self.memory_hint.text()) and not self._ocr_in_progress)

    def _remember_area_changed(self, enabled):
        from capture_regions import memory_keys, memory_control_modes, text
        if not self._area_memory_available:
            with QtCore.QSignalBlocker(self.remember_area_checkbox):
                self.remember_area_checkbox.setChecked(False)
            return
        enabled_key, area_key = memory_keys(self.mode)
        updates = {enabled_key: bool(enabled)}
        config = get_cached_ocr_config()
        if not isinstance(config.get('capture_area_memory_modes'), (list, tuple)):
            # Materialize legacy permissions before changing their old boolean;
            # otherwise disabling memory would also hide the switch next time.
            updates['capture_area_memory_modes'] = list(memory_control_modes(config))
        if not enabled:
            updates[area_key] = None
        if not _write_ocr_config_updates(updates):
            with QtCore.QSignalBlocker(self.remember_area_checkbox):
                self.remember_area_checkbox.setChecked(not enabled)
            self.memory_hint.setText(text(self._memory_locale, 'save_error'))
        elif not enabled:
            self._preview_rect = None
            self.memory_hint.clear()
        else:
            self._restore_area(get_cached_ocr_config())
        self._update_memory_actions()
        self.update_combo_position()
        self.update()

    def _repeat_area(self):
        if self._ocr_in_progress or self._region_gesture is not None or self._preview_rect is None:
            return
        if any(combo is not None and combo.view().isVisible() for combo in (self.lang_combo, self.target_lang_combo)):
            return
        # Recheck screen identity at confirmation, not only when opening.
        from capture_regions import encode_area, screen_identity, text
        try:
            valid_screen = (self._active_screen in QApplication.screens()
                            and screen_identity(self._active_screen) == self._preview_screen_identity
                            and self.geometry() == self._active_screen.geometry())
        except RuntimeError:
            valid_screen = False
        if not valid_screen or encode_area(self._preview_rect.translated(self.geometry().topLeft()), self._active_screen) is None:
            self._preview_rect = None
            self.memory_hint.setText(text(self._memory_locale, 'unavailable'))
            self._update_memory_actions()
            self.update()
            return
        self._accept_capture_region(QtCore.QRect(self._preview_rect))

    def _accept_capture_region(self, rect):
        if self._ocr_in_progress:
            return
        rect = QtCore.QRect(rect).normalized().intersected(self.rect())
        if rect.width() < 8 or rect.height() < 8 or rect.width()*rect.height() < 180:
            return
        if self.lang_combo.currentData() is None or (self.mode == 'translate' and self.target_lang_combo.currentData() is None):
            locale = get_cached_ocr_config().get('interface_language', 'en')
            QMessageBox.information(self, ocr_ui_text(locale, 'language_packages'), ocr_ui_text(locale, 'install_languages_first'))
            self.close()
            return
        if self._area_memory_available and self.remember_area_checkbox.isChecked():
            from capture_regions import encode_area, memory_keys
            _, area_key = memory_keys(self.mode)
            area = encode_area(rect.translated(self.geometry().topLeft()), self._active_screen)
            if area is not None:
                self._area_save_warning = not _write_ocr_config_updates({area_key: area})
        self.last_rect = rect
        self._preview_rect = None
        self._capture_retry_pending = False
        self._ocr_in_progress = True
        self._ocr_status_text = self._default_ocr_status_text()
        self.start_point = self.end_point = None
        self._selection_started_at = None
        self.capture_toolbar.hide()
        self.memory_hint.hide()
        self.update()
        session_id = self._session_id
        self._capture_config = deepcopy(get_cached_ocr_config())
        self._capture_translator = self._capture_config.get("translator_engine", "Google")
        self._flush_selection_paint_before_capture()
        # Flushing the selection dispatches native events, including stop,
        # monitor removal or another selection of the same mode.
        if self._ignore_ocr_results or self._session_id != session_id:
            return
        try:
            self.capture_and_copy(rect)
        except Exception as exc:
            _log_ocr_exception(f"[OCR:{session_id}] Could not begin recognition", exc)
            if not self._ignore_ocr_results and self._session_id == session_id:
                self._allow_capture_retry(rect)

    def _allow_capture_retry(self, rect):
        from capture_regions import screen_identity, text as capture_text
        self.ocr_worker = None
        self._ocr_in_progress = False
        self._ocr_worker_session_id = None
        self._ocr_status_text = ""
        self._last_ocr_raw_capture = None
        self._last_ocr_pil_variants = []
        self._capture_retry_pending = True
        notify_current_activity('error', f'ocr:{id(self)}')
        if self._active_screen is not None:
            self._preview_rect = QtCore.QRect(rect)
            self._preview_screen_identity = screen_identity(self._active_screen)
        self.memory_hint.setText(capture_text(
            get_cached_ocr_config().get("interface_language", "en"), "capture_error"))
        self.capture_toolbar.show()
        self.memory_panel.show()
        for control in (self.lang_combo, self.translate_arrow_label, self.target_lang_combo):
            if control is not None:
                control.show()
        self._update_memory_actions()
        self.update_combo_position()
        self.update()

    def _populate_translate_target_combo(self, selected_target=None):
        if self.target_lang_combo is None:
            return
        source_code = self.lang_combo.currentData()
        target_code = default_target_for_source(source_code, selected_target or self.current_target_language)
        self.target_lang_combo.blockSignals(True)
        try:
            self.target_lang_combo.clear()
            target_codes = _translation_targets_for_source(source_code, get_cached_ocr_config()) if source_code else []
            for language in APP_LANGUAGES:
                if language.code not in target_codes:
                    continue
                self.target_lang_combo.addItem(
                    _cached_qt_icon(language_icon_path(language.code)),
                    language.short_label,
                    language.code,
                )
            if self.target_lang_combo.count() == 0:
                interface_language = get_cached_ocr_config().get("interface_language", "en")
                self.target_lang_combo.addItem(
                    ocr_ui_text(interface_language, "no_installed_translation_pairs"),
                    None,
                )
                self.target_lang_combo.set_unavailable_reason(self.target_lang_combo.currentText())
            else:
                self.target_lang_combo.set_unavailable_reason()
                idx = self.target_lang_combo.findData(target_code)
                self.target_lang_combo.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.target_lang_combo.blockSignals(False)
        self.current_target_language = self.target_lang_combo.currentData() or default_target_for_source(source_code)
        self._update_translate_swap_enabled()

    def _refresh_available_language_choices(self, config):
        available_codes = installed_ocr_language_codes(config=config)
        missing_key = "no_installed_translation_pairs" if available_codes else "no_installed_languages"
        pair = None
        if self.mode == "translate":
            saved = _configured_ocr_translate_pair(config)
            available_codes, pair = _capture_translation_choice(config, available_codes, *saved)
            self._temporary_pair = pair if pair != saved else None
        current_codes = [self.lang_combo.itemData(index) for index in range(self.lang_combo.count())]
        if current_codes == available_codes:
            return pair
        self.lang_combo.blockSignals(True)
        try:
            self.lang_combo.clear()
            for language in APP_LANGUAGES:
                if language.code not in available_codes:
                    continue
                self.lang_combo.addItem(
                    _cached_qt_icon(language_icon_path(language.code)),
                    language.short_label,
                    language.code,
                )
            if self.lang_combo.count() == 0:
                interface_language = config.get("interface_language", "en")
                self.lang_combo.addItem(
                    ocr_ui_text(interface_language, missing_key),
                    None,
                )
                self.lang_combo.set_unavailable_reason(self.lang_combo.currentText())
            else:
                self.lang_combo.set_unavailable_reason()
        finally:
            self.lang_combo.blockSignals(False)
        return pair

    def _current_translate_pair(self):
        source_code = _combo_data_to_ocr_language(self.lang_combo.currentData(), "en")
        target_code = None
        if self.target_lang_combo is not None:
            target_code = self.target_lang_combo.currentData()
        return source_code, default_target_for_source(source_code, target_code)

    def _update_translate_swap_enabled(self):
        button = self.translate_arrow_label
        if button is None or self.target_lang_combo is None:
            return
        source = self.lang_combo.currentData()
        target = self.target_lang_combo.currentData()
        reverse_targets = (
            _translation_targets_for_source(str(target), get_cached_ocr_config())
            if target else []
        )
        button.setEnabled(
            bool(
                source
                and target
                and self.lang_combo.findData(target) >= 0
                and str(source) in reverse_targets
            )
        )

    def _swap_translate_languages(self):
        if self.target_lang_combo is None:
            return
        source = self.lang_combo.currentData()
        target = self.target_lang_combo.currentData()
        if not source or not target or self.lang_combo.findData(target) < 0:
            self._update_translate_swap_enabled()
            return
        if str(source) not in _translation_targets_for_source(str(target), get_cached_ocr_config()):
            self._update_translate_swap_enabled()
            return
        self._updating_language_controls = True
        try:
            self.lang_combo.setCurrentIndex(self.lang_combo.findData(target))
            self.current_language = str(target)
            self.current_target_language = str(source)
            self._populate_translate_target_combo(str(source))
            target_index = self.target_lang_combo.findData(source)
            if target_index >= 0:
                self.target_lang_combo.setCurrentIndex(target_index)
        finally:
            self._updating_language_controls = False
        source_code, target_code = self._current_translate_pair()
        self.current_language = source_code
        self.current_target_language = target_code
        self._temporary_pair = None
        _write_ocr_config_updates({
            "last_ocr_language": source_code,
            "ocr_translate_source_language": source_code,
            "ocr_translate_target_language": target_code,
        })
        self._update_translate_swap_enabled()

    def _refresh_language_controls_from_config(self, config):
        self._updating_language_controls = True
        try:
            pair = self._refresh_available_language_choices(config)
            if self.mode == "translate":
                source_code, target_code = pair
                source_idx = self.lang_combo.findData(source_code)
                if source_idx >= 0:
                    self.lang_combo.setCurrentIndex(source_idx)
                self.current_language = self.lang_combo.currentData() or source_code
                self.current_target_language = target_code
                self._populate_translate_target_combo(target_code)
            else:
                language_code = _normalize_app_language_code(
                    config.get("last_ocr_language", self.current_language),
                    "ru",
                )
                idx = self.lang_combo.findData(language_code)
                if idx < 0 and self.lang_combo.count():
                    idx = 0  # saved language is not installed for this engine
                if idx >= 0:
                    self.lang_combo.setCurrentIndex(idx)
                self.current_language = self.lang_combo.currentData() or language_code
        finally:
            self._updating_language_controls = False

    @staticmethod
    def _get_active_screen():
        cursor_pos = QtGui.QCursor.pos()
        return QApplication.screenAt(cursor_pos) or QApplication.primaryScreen()

    def _freeze_required(self):
        """Whether the overlay must paint a screenshot instead of being see-through.

        A translucent window only looks translucent where a compositing manager
        is running. GNOME and KDE composite; openbox, i3 and a plain XFCE do not,
        and there the selection overlay comes out solid black — the user drags a
        box across a black screen. Linux uses a frozen screenshot regardless of
        the setting, ensuring that the screen stays visible during selection.
        Windows composites always and keeps the setting.
        """
        if platform_support.IS_LINUX or platform_support.IS_MAC:
            return True
        return bool(self._freeze_screen_on_ocr)

    def _capture_frozen_background(self, screen_rect):
        session_id = getattr(self, "_session_id", "unknown")
        if not self._freeze_required() or screen_rect.isNull():
            self._frozen_background = None
            self._frozen_background_rect = QtCore.QRect()
            logging.debug(
                f"[OCR:{session_id}] Frozen background skipped; required={self._freeze_required()}, "
                f"screen_rect=({_rect_to_text(screen_rect)})"
            )
            return

        try:
            frozen_bg = None
            target_screen = self._active_screen or self._get_active_screen()
            if target_screen is not None:
                capture_mode = f"capture:{self.mode}"
                shot = grab_screen_pixmap(target_screen, capture_mode=capture_mode)
                if self._ignore_ocr_results is True or session_id != self._session_id:
                    return
                logging.debug(
                    f"[OCR:{session_id}] Frozen grab attempt full screen; screen={_screen_to_text(target_screen)}, "
                    f"shot_null={shot.isNull()}, shot_size={shot.width()}x{shot.height()}, dpr={shot.devicePixelRatio():.3f}"
                )
                # Cocoa already requests exact bounds. A Wayland region grab
                # reopens the same permission portal the user may have closed.
                if (shot.isNull() and not platform_support.IS_MAC
                        and not (platform_support.IS_LINUX and platform_support.is_wayland())):
                    shot = grab_screen_pixmap(target_screen, 0, 0, screen_rect.width(), screen_rect.height(),
                                              capture_mode=capture_mode)
                    if self._ignore_ocr_results is True or session_id != self._session_id:
                        return
                    logging.debug(
                        f"[OCR:{session_id}] Frozen grab retry; shot_null={shot.isNull()}, "
                        f"shot_size={shot.width()}x{shot.height()}, dpr={shot.devicePixelRatio():.3f}"
                    )
                if not shot.isNull():
                    frozen_bg = shot

            if frozen_bg is not None:
                self._frozen_background = frozen_bg
                self._frozen_background_rect = screen_rect
                logging.info(
                    f"[OCR:{session_id}] Frozen background captured; rect=({_rect_to_text(screen_rect)}), "
                    f"size={frozen_bg.width()}x{frozen_bg.height()}"
                )
            else:
                self._frozen_background = None
                self._frozen_background_rect = QtCore.QRect()
                logging.warning(f"[OCR:{session_id}] Frozen background not captured; drawn_any=False")
        except _CaptureRequestDeclined:
            self._frozen_background = None
            self._frozen_background_rect = QtCore.QRect()
            raise
        except Exception as e:
            logging.exception(f"[OCR:{session_id}] Failed to capture frozen OCR background: {e}")
            self._frozen_background = None
            self._frozen_background_rect = QtCore.QRect()

    def show_overlay(self, *, repeat=None):
        session_id = self._session_id
        try:
            self._cancel_area_translation()
            self._session_id = _new_ocr_session_id(self.mode)
            session_id = self._session_id
            self._capture_translator = None
            self._capture_config = None
            self._result_area = None
            self.start_point = None
            self.end_point = None
            self.last_rect = None
            self._preview_rect = None
            self._region_gesture = None
            self._selection_started_at = None
            self._move_event_count = 0
            self._last_move_log_ts = 0.0
            self._ocr_in_progress = False
            self._ignore_ocr_results = False
            self._handling_ocr_result = False
            self._ocr_worker_session_id = None
            self._ocr_status_text = ""
            self._last_ocr_raw_capture = None
            self._last_ocr_pil_variants = []
            self._last_ocr_capture_meta = {}
            logging.info(f"[OCR:{self._session_id}] Showing overlay; mode={self.mode}")
            config = get_cached_ocr_config()
            self._freeze_screen_on_ocr = config.get("freeze_screen_on_ocr", False)
            self._dim_screen_during_ocr = bool(config.get("dim_screen_during_ocr", False))
            self._ocr_dim_strength = ocr_dim_strength(config)
            self._refresh_language_controls_from_config(config)
            self.setWindowOpacity(1.0)

            # Активный монитор — тот, где находится курсор в момент запуска OCR.
            # Оверлей и заморозка работают только на нем.
            self._active_screen = self._get_active_screen()
            display_state = _capture_display_state(self._active_screen)
            if display_state is None:
                raise _CaptureRequestDeclined("No active screen is available")
            # Control DPI follows the same monitor as the selection surface.
            self.screen = self._active_screen
            style_capture_controls(self, config, (self.lang_combo, self.translate_arrow_label, self.target_lang_combo))
            self._refresh_memory_controls(config)
            overlay_rect = display_state[0]

            self.setGeometry(overlay_rect)
            self._restore_area(config)
            # A hotkey or a result card can repeat only a validated rectangle on
            # this display. Never silently capture a different screen or scale.
            immediate = False
            if repeat is not None and self.mode == "translate":
                from capture_regions import resolve_area, screen_identity
                global_area = resolve_area(repeat, self._active_screen)
                if global_area is not None:
                    self._preview_rect = global_area.translated(-self.geometry().topLeft())
                    self._preview_screen_identity = screen_identity(self._active_screen)
                    # Legacy records lack a device ratio. Keep them as a preview
                    # until the user confirms the selection on the new display.
                    immediate = 'dpr' in repeat['screen'] and sum(
                        resolve_area(repeat, screen) is not None for screen in QApplication.screens()
                    ) == 1
                else:
                    self._preview_rect = None
                self._update_memory_actions()
            logging.info(
                f"[OCR:{self._session_id}] Active screen: {_screen_to_text(self._active_screen)}; "
                f"overlay_rect=({_rect_to_text(overlay_rect)}); freeze={self._freeze_required()}; "
                f"all_screens={[ _screen_to_text(scr) for scr in QApplication.screens() ]}"
            )
            self._capture_frozen_background(overlay_rect)
            if self._ignore_ocr_results or self._session_id != session_id:
                return
            if _capture_display_state(self._active_screen) != display_state:
                self._frozen_background = None
                self._frozen_background_rect = QtCore.QRect()
                raise _CaptureRequestDeclined("The selected display changed during capture")
            _watch_capture_display(self, self._active_screen, display_state)

            # A pooled selection toolbar must not flash over a repeated capture.
            if immediate:
                self.capture_toolbar.hide()
            self.show()
            self.raise_()
            self.activateWindow()
            self.setWindowState(self.windowState() & ~QtCore.Qt.WindowMinimized | QtCore.Qt.WindowActive)
            self._force_topmost()
            QtCore.QTimer.singleShot(80, self._force_topmost)
            QtCore.QTimer.singleShot(220, self._force_topmost)

            # Ensure combo is visible and raised
            self.lang_combo.setVisible(True)
            self.lang_combo.raise_()
            if self.translate_arrow_label is not None:
                self.translate_arrow_label.setVisible(True)
                self.translate_arrow_label.raise_()
            if self.target_lang_combo is not None:
                self.target_lang_combo.setVisible(True)
                self.target_lang_combo.raise_()
            QApplication.processEvents()
            if self._ignore_ocr_results or self._session_id != session_id:
                return
            if immediate and self._preview_rect is not None:
                self._repeat_area()
                if self._ocr_in_progress or self._ignore_ocr_results or self._session_id != session_id:
                    return
            self.memory_panel.setVisible(self._area_memory_available)
            self.capture_toolbar.show()
            self.update_combo_position()
            self.capture_toolbar.raise_()
            self.setFocus(QtCore.Qt.OtherFocusReason)

            logging.info(
                f"[OCR:{self._session_id}] Controls: source_geom=({_rect_to_text(self.lang_combo.geometry())}), "
                f"source_visible={self.lang_combo.isVisible()}, "
                f"target_geom=({_rect_to_text(self.target_lang_combo.geometry()) if self.target_lang_combo else 'None'}), "
                f"source={self.lang_combo.currentData()}, target={self.target_lang_combo.currentData() if self.target_lang_combo else None}"
            )

            self.update()
            logging.info(f"[OCR:{self._session_id}] Overlay show command executed.")
        except _CaptureRequestDeclined:
            raise
        except Exception as e:
            logging.exception(f"[OCR:{getattr(self, '_session_id', 'unknown')}] Error showing overlay: {e}")
            if not sip.isdeleted(self) and self._session_id == session_id:
                # Opening may fail after registering the new owner, while the
                # native surface is being replaced. Do not lose the next hotkey.
                self.close()

    def _force_topmost(self):
        """Keep the selection overlay above regular and topmost app windows."""
        try:
            if not self.isVisible():
                return
            # Raising the parent while a native QComboBox popup is open steals
            # focus from that popup on Windows. The list remains visible, but
            # the clicked row is never committed. Delayed topmost retries run
            # shortly after the overlay appears, exactly when a fast user opens
            # the language list, so leave the already-topmost window alone until
            # the popup closes.
            for combo in (self.lang_combo, self.target_lang_combo):
                if combo is not None and combo.view().isVisible():
                    return
            self.raise_()
            if sys.platform == "win32":
                hwnd = int(self.winId())
                HWND_TOPMOST = -1
                SWP_NOSIZE = 0x0001
                SWP_NOMOVE = 0x0002
                SWP_SHOWWINDOW = 0x0040
                ctypes.windll.user32.SetWindowPos(
                    hwnd,
                    HWND_TOPMOST,
                    0,
                    0,
                    0,
                    0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW,
                )
        except Exception:
            pass

    def resizeEvent(self, event):
        self.update_combo_position()
        super().resizeEvent(event)

    def update_combo_position(self):
        if not hasattr(self, 'capture_toolbar'):
            return  # resizeEvent can arrive before capture controls exist.
        screen = self._active_screen or self._get_active_screen() or QApplication.primaryScreen()
        bounds = screen.geometry() if screen else self.geometry()
        local = bounds.translated(-self.geometry().topLeft())
        factor = self.property('ui_effective_scale') or 1.
        grid = self.capture_toolbar_grid
        self.capture_toolbar.ensurePolished()
        margins = grid.contentsMargins()
        frame = self.capture_toolbar.contentsMargins()
        maximum = max(80, min(self.width(), local.width()) - round(24*factor))
        content_width = max(1, maximum-margins.left()-margins.right()-frame.left()-frame.right())
        for control in (self.remember_area_checkbox, self.repeat_area_button):
            control.ensurePolished()
            control.setMinimumWidth(control.sizeHint().width())
        self.memory_grid.removeWidget(self.repeat_area_button)
        self.memory_grid.addWidget(self.repeat_area_button, 0, 1)
        self.memory_grid.invalidate()
        if self.memory_grid.sizeHint().width() > content_width:
            self.memory_grid.removeWidget(self.repeat_area_button)
            self.memory_grid.addWidget(self.repeat_area_button, 1, 0)
        self.memory_grid.invalidate()
        self.memory_panel.setMinimumSize(self.memory_grid.minimumSize())
        languages = self.capture_languages.layout()
        languages.invalidate()
        controls = [item for item in (self.lang_combo, self.translate_arrow_label, self.target_lang_combo)
                    if item is not None]
        language_margins = languages.contentsMargins()
        # Fractional monitor DPI can round the layout's aggregate hint down
        # while each fixed-size field rounds up. Keep the actual field edges
        # inside their intermediate panel as well as the outer toolbar.
        self.capture_languages.setMinimumSize(
            sum(item.width() for item in controls) + languages.spacing() * max(0, len(controls)-1)
                + language_margins.left() + language_margins.right(),
            max((item.height() for item in controls), default=0)
                + language_margins.top() + language_margins.bottom())
        inline_width = (self.capture_languages.sizeHint().expandedTo(self.capture_languages.minimumSize()).width()
                        + self.memory_panel.sizeHint().expandedTo(self.memory_panel.minimumSize()).width()
                        + self.capture_close_button.width() + 1 + 3*grid.horizontalSpacing())
        for widget in (self.capture_languages, self.capture_separator, self.memory_panel, self.capture_close_button):
            grid.removeWidget(widget)
        for column in range(4):
            grid.setColumnStretch(column, 0)
        inline = inline_width <= content_width
        controls_available = self._area_memory_available or self._capture_retry_pending
        self.capture_separator.setVisible(controls_available and inline)
        self.memory_panel.setVisible(controls_available and not self._ocr_in_progress)
        grid.addWidget(self.capture_languages, 0, 0, QtCore.Qt.AlignVCenter)
        if not controls_available:
            grid.addWidget(self.capture_close_button, 0, 1, QtCore.Qt.AlignVCenter)
        elif inline:
            grid.addWidget(self.capture_separator, 0, 1, QtCore.Qt.AlignVCenter)
            grid.addWidget(self.memory_panel, 0, 2, QtCore.Qt.AlignVCenter)
            grid.addWidget(self.capture_close_button, 0, 3, QtCore.Qt.AlignVCenter)
        else:
            grid.addWidget(self.capture_close_button, 0, 1, QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            grid.addWidget(self.memory_panel, 1, 0, 1, 2)
        grid.invalidate()
        # The frame's border consumes space outside its layout margins. Using
        # the grid hint alone makes every child row two pixels too small and
        # clips the language flags and checkbox card along their edges.
        size = self.capture_toolbar.sizeHint()
        self.capture_toolbar.setFixedSize(min(maximum, size.width()), size.height())
        grid.activate()
        x = local.center().x()-self.capture_toolbar.width()//2
        y = local.top()+round(16*factor)
        self.capture_toolbar.move(x, y)
        self.memory_hint.setFixedWidth(min(maximum, max(round(400*factor), self.capture_toolbar.width())))
        self.memory_hint.adjustSize()
        self.memory_hint.move(local.center().x()-self.memory_hint.width()//2,
                              self.capture_toolbar.geometry().bottom()+round(6*factor))

    def _flush_selection_paint_before_capture(self):
        session_id = getattr(self, "_session_id", "unknown")
        try:
            started = time.perf_counter()
            self.repaint()
            QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents)
            # On Windows the compositor can lag one frame behind the widget state.
            # A tiny wait prevents capturing our own selection rectangle on small snippets.
            if self._frozen_background is None:
                QtCore.QThread.msleep(16)
                QApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents)
            elapsed_ms = (time.perf_counter() - started) * 1000.0
            logging.info(f"[OCR:{session_id}] Selection overlay paint flushed before capture; elapsed_ms={elapsed_ms:.1f}")
        except Exception as e:
            logging.warning(f"[OCR:{session_id}] Failed to flush overlay paint before capture: {e}")

    def _default_ocr_status_text(self):
        lang = get_cached_ocr_config().get("interface_language", "en")
        return ocr_ui_text(lang, "recognizing")

    @QtCore.pyqtSlot(str)
    def _set_ocr_status_text(self, text):
        if self._ignore_ocr_results or self.sender() is not self.ocr_worker:
            return
        self._ocr_status_text = str(text or "")
        self.update()

    @QtCore.pyqtSlot()
    def _release_area_worker(self):
        if self.sender() is self.ocr_worker:
            self.ocr_worker = None

    def _screen_removed(self, screen):
        if screen is self._active_screen:
            self._active_screen = None
            self.close()

    def _display_changed(self):
        if self.isVisible() and _capture_display_state(self._active_screen) != self._captured_display:
            self.close()

    def closeEvent(self, event):
        # Сначала убираем себя из активных оверлеев
        notify_current_activity('idle', f'ocr:{id(self)}', only_if_busy=True)
        try:
            for active_mode, overlay in list(_ACTIVE_OVERLAYS.items()):
                if overlay is self:
                    _ACTIVE_OVERLAYS[active_mode] = None
        except Exception:
            pass
        if not self._handling_ocr_result:
            self._cancel_area_translation()
            self._ignore_ocr_results = True
            self._ocr_worker_session_id = None
            self._ocr_in_progress = False
            worker = getattr(self, "ocr_worker", None)
            if worker is not None:
                try:
                    if hasattr(worker, "cancel"):
                        worker.cancel()
                    else:
                        worker.requestInterruption()
                except Exception:
                    pass
                try:
                    worker.result_ready.disconnect()
                except Exception:
                    pass
        self.ocr_worker = None
        self._last_ocr_raw_capture = None
        self._last_ocr_pil_variants = []
        self._frozen_background = None
        self._frozen_background_rect = QtCore.QRect()
        try:
            from mode_coordinator import release_mode
            if _ACTIVE_OVERLAYS.get(self.mode) is None:
                release_mode(f"capture:{self.mode}")
        except Exception:
            pass
        super().closeEvent(event)
        if self._area_save_warning:
            self._area_save_warning = False
            from capture_regions import show_save_warning
            QtCore.QTimer.singleShot(0, lambda: show_save_warning(self._memory_locale))
        # A portal or native permission dialog can still process timers after
        # a newer hotkey has been pressed twice and the active mode is idle again.
        from mode_coordinator import idle_generation
        generation = idle_generation()
        if generation is not None and not QtCore.QCoreApplication.closingDown():
            QtCore.QTimer.singleShot(100, functools.partial(_safe_prepare_overlay, self.mode, generation))

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        # Затемнение снова управляется настройкой. По умолчанию оно выключено,
        # чтобы сохранить привычное поведение существующих установок.
        no_dimming = not self._dim_screen_during_ocr

        # Only the explicit capture action can acquire a frame or open a portal.
        has_frozen_frame = self._frozen_background is not None and not self._frozen_background.isNull()
        if has_frozen_frame:
            painter.drawPixmap(0, 0, self._frozen_background)

        # Если не требуется затемнение, рисуем минимальный невидимый фон для перехвата мыши
        if not no_dimming:
            alpha = round(255 * max(0, min(80, self._ocr_dim_strength)) / 100)
            painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, alpha))
        else:
            # Минимальное затемнение (практически невидимое) для перехвата событий мыши
            # Без этого окно полностью прозрачно и клики проваливаются сквозь него
            painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 5))

        rect = (QtCore.QRect(self.start_point, self.end_point).normalized()
                if self.start_point is not None and self.end_point is not None else self._preview_rect)
        if rect is not None:

            # Очищаем внутреннюю область (если было затемнение)
            if not no_dimming:
                painter.setCompositionMode(QtGui.QPainter.CompositionMode_Clear)
                painter.fillRect(rect, QtGui.QColor(0, 0, 0, 0))
                painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceOver)
                if has_frozen_frame:
                    painter.drawPixmap(rect, crop_frozen_pixmap(self._frozen_background, rect))
            else:
                # В режиме без затемнения добавляем легкий полупрозрачный белый фон
                # чтобы область выделения была видна
                painter.fillRect(rect, QtGui.QColor(255, 255, 255, 30))

            # Photoshop-style рамка: голубая с эффектом свечения
            # Внешнее свечение (glow effect)
            glow_pen = QtGui.QPen(QtGui.QColor(80, 160, 255, 60), 5)
            glow_pen.setStyle(QtCore.Qt.SolidLine)
            painter.setPen(glow_pen)
            painter.drawRect(rect.adjusted(-2, -2, 2, 2))

            # Основная рамка (яркая голубая, как в Photoshop)
            main_pen = QtGui.QPen(QtGui.QColor(80, 160, 255, 255), 1)
            main_pen.setStyle(QtCore.Qt.SolidLine)
            painter.setPen(main_pen)
            painter.drawRect(rect)

            # Внутренняя светлая рамка для контраста
            inner_pen = QtGui.QPen(QtGui.QColor(200, 230, 255, 100), 1)
            inner_pen.setStyle(QtCore.Qt.SolidLine)
            painter.setPen(inner_pen)
            painter.drawRect(rect.adjusted(1, 1, -1, -1))
            if self._preview_rect is not None and self.start_point is None:
                painter.setBrush(QtGui.QColor(220, 235, 255))
                for point in (rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()):
                    painter.drawRect(QtCore.QRect(point-QtCore.QPoint(3, 3), QtCore.QSize(6, 6)))

        if self._ocr_in_progress and getattr(self, "_ocr_status_text", ""):
            text = self._ocr_status_text
            font = QtGui.QFont("Segoe UI", 11)
            font.setWeight(QtGui.QFont.DemiBold)
            painter.setFont(font)
            metrics = QtGui.QFontMetrics(font)
            text_width = min(metrics.horizontalAdvance(text), max(120, self.width() - 80))
            box_width = min(max(220, text_width + 36), max(220, self.width() - 40))
            box_height = 42
            status_top = 132 if self.height() >= 220 else max(78, self.height() - box_height - 20)
            box = QtCore.QRect(
                max(20, (self.width() - box_width) // 2),
                status_top,
                box_width,
                box_height,
            )
            painter.setPen(QtGui.QPen(QtGui.QColor(140, 170, 210, 170), 1))
            painter.setBrush(QtGui.QColor(18, 22, 30, 232))
            painter.drawRoundedRect(box, 10, 10)
            painter.setPen(QtGui.QColor(245, 248, 252))
            painter.drawText(box.adjusted(14, 0, -14, 0), QtCore.Qt.AlignCenter, text)

        painter.end()

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            if self._ocr_in_progress:
                logging.info(f"[OCR:{self._session_id}] Mouse press ignored while OCR is already running")
                return
            if self._preview_rect is not None and self._preview_rect.adjusted(-6, -6, 6, 6).contains(event.pos()):
                rect = self._preview_rect
                edges = tuple(abs(value-target) <= 6 for value, target in (
                    (event.x(), rect.left()), (event.x(), rect.right()),
                    (event.y(), rect.top()), (event.y(), rect.bottom())))
                self._region_gesture = (event.pos(), QtCore.QRect(rect), edges)
                self._update_memory_actions()
                event.accept()
                return
            self._preview_rect = None
            self._capture_retry_pending = False
            self.memory_hint.clear()
            self._update_memory_actions()
            self.start_point = event.pos()
            self.end_point = self.start_point
            self._selection_started_at = time.monotonic()
            self._move_event_count = 0
            self._last_move_log_ts = 0.0
            logging.info(
                f"[OCR:{self._session_id}] Selection start; "
                f"local=({_point_to_text(event.pos())}), global=({_point_to_text(event.globalPos())}), "
                f"overlay=({_rect_to_text(self.geometry())}), active_screen={_screen_to_text(self._active_screen)}"
            )
            self.update()
        elif event.button() == QtCore.Qt.RightButton:
            # ПКМ отменяет только текущее выделение. Главное окно, трей и
            # глобальные горячие клавиши должны продолжать работать.
            logging.info(f"[OCR:{self._session_id}] Right click cancels overlay")
            self.close()

    def mouseMoveEvent(self, event):
        if self._region_gesture is not None:
            start, original, edges = self._region_gesture
            delta = event.pos()-start
            rect = QtCore.QRect(original)
            if not any(edges):
                rect.moveTopLeft(QtCore.QPoint(max(0, min(self.width()-rect.width(), rect.x()+delta.x())),
                                              max(0, min(self.height()-rect.height(), rect.y()+delta.y()))))
            else:
                if edges[0]: rect.setLeft(max(0, min(rect.right()-7, original.left()+delta.x())))
                if edges[1]: rect.setRight(min(self.width()-1, max(rect.left()+7, original.right()+delta.x())))
                if edges[2]: rect.setTop(max(0, min(rect.bottom()-7, original.top()+delta.y())))
                if edges[3]: rect.setBottom(min(self.height()-1, max(rect.top()+7, original.bottom()+delta.y())))
            self._preview_rect = rect
            self.update()
            event.accept()
            return
        if self.start_point is None and self._preview_rect is not None:
            rect = self._preview_rect
            point = event.pos()
            horizontal = abs(point.x()-rect.left()) <= 6 or abs(point.x()-rect.right()) <= 6
            vertical = abs(point.y()-rect.top()) <= 6 or abs(point.y()-rect.bottom()) <= 6
            if rect.adjusted(-6, -6, 6, 6).contains(point):
                cursor = QtCore.Qt.SizeFDiagCursor if horizontal and vertical else QtCore.Qt.SizeHorCursor if horizontal else QtCore.Qt.SizeVerCursor if vertical else QtCore.Qt.SizeAllCursor
            else:
                cursor = QtCore.Qt.CrossCursor
            self.setCursor(cursor)
        if self.start_point is not None:
            self.end_point = event.pos()
            self._move_event_count += 1
            now = time.monotonic()
            if self._move_event_count <= 3 or self._move_event_count % 10 == 0 or now - self._last_move_log_ts > 0.5:
                rect = QtCore.QRect(self.start_point, self.end_point).normalized()
                logging.debug(
                    f"[OCR:{self._session_id}] Selection move #{self._move_event_count}; "
                    f"local=({_point_to_text(event.pos())}), global=({_point_to_text(event.globalPos())}), "
                    f"rect=({_rect_to_text(rect)})"
                )
                self._last_move_log_ts = now
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and self._region_gesture is not None:
            self.mouseMoveEvent(event)
            self._region_gesture = None
            self._update_memory_actions()
            event.accept()
            return
        if event.button() == QtCore.Qt.LeftButton and self.start_point is not None and self.end_point is not None:
            self.end_point = event.pos()
            rect = QtCore.QRect(self.start_point, self.end_point).normalized()
            elapsed_ms = int((time.monotonic() - self._selection_started_at) * 1000) if self._selection_started_at else -1
            logging.info(
                f"[OCR:{self._session_id}] Selection release; "
                f"local=({_point_to_text(event.pos())}), global=({_point_to_text(event.globalPos())}), "
                f"rect=({_rect_to_text(rect)}), moves={self._move_event_count}, elapsed_ms={elapsed_ms}"
            )
            # Отклоняем случайные релизы/микроклики: они часто дают 10-15 px и гарантированно ломают OCR.
            if self._selection_started_at is None:
                logging.warning(
                    f"[OCR:{self._session_id}] Selection ignored: release without tracked mouse press; "
                    f"rect=({_rect_to_text(rect)})"
                )
                self.start_point = None
                self.end_point = None
                self._selection_started_at = None
                self.update()
                return
            min_area = 180
            if rect.width() < 8 or rect.height() < 8 or (rect.width() * rect.height()) < min_area:
                logging.info(
                    f"[OCR:{self._session_id}] Selection too small/noisy "
                    f"({rect.width()}x{rect.height()}, area={rect.width() * rect.height()}), ignoring"
                )
                self.start_point = None
                self.end_point = None
                self._selection_started_at = None
                self.update()
                return
            self._accept_capture_region(rect)
        elif event.button() == QtCore.Qt.LeftButton:
            logging.warning(
                f"[OCR:{self._session_id}] Selection release ignored because start/end is missing; "
                f"start={_point_to_text(self.start_point)}, end={_point_to_text(self.end_point)}, "
                f"local=({_point_to_text(event.pos())}), global=({_point_to_text(event.globalPos())})"
            )

    def on_language_changed(self, index):
        """Сохраняет выбранный язык в конфиг при изменении"""
        if getattr(self, "_updating_language_controls", False):
            return
        combo_data = self.lang_combo.currentData()
        if combo_data is None:
            return
        language_code = _combo_data_to_ocr_language(combo_data, "ru")
        if language_code:
            previous_source = self.current_language
            self.current_language = language_code
            updates = {"last_ocr_language": language_code}
            if self.mode == "translate":
                self._temporary_pair = None
                source_code = _combo_data_to_ocr_language(combo_data, "en")
                if self.sender() is self.lang_combo:
                    self._updating_language_controls = True
                    try:
                        preferred = (previous_source if source_code == self.current_target_language
                                     else self.current_target_language)
                        self._populate_translate_target_combo(preferred)
                    finally:
                        self._updating_language_controls = False
                source_code, target_code = self._current_translate_pair()
                self.current_language = source_code
                self.current_target_language = target_code
                updates["last_ocr_language"] = source_code
                updates["ocr_translate_source_language"] = source_code
                updates["ocr_translate_target_language"] = target_code
                self._update_translate_swap_enabled()
            if _write_ocr_config_updates(updates):
                logging.info(f"Saved OCR language: {updates['last_ocr_language']}")

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            logging.info("Нажата клавиша ESC, завершаем OCR.")
            self.close()
        elif event.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            self._repeat_area()
            event.accept()
        elif event.key() in (QtCore.Qt.Key_Left, QtCore.Qt.Key_Right, QtCore.Qt.Key_Up, QtCore.Qt.Key_Down) and not self._ocr_in_progress:
            from keyboard_navigation import edit_area, text as keyboard_text
            from capture_regions import screen_identity
            self._preview_rect = edit_area(self._preview_rect, self.rect(), event.key(), event.modifiers())
            self._preview_screen_identity = screen_identity(self._active_screen)
            self.memory_hint.setText(keyboard_text(self._memory_locale, 'area'))
            self._update_memory_actions()
            self.update_combo_position()
            self.update()
            event.accept()
        else:
            super().keyPressEvent(event)

    def get_ocr_engine(self):
        """Keep the engine chosen when this region was accepted."""
        config = getattr(self, '_capture_config', None)
        if config is None:
            config = get_cached_ocr_config()
        return usable_ocr_engine(config.get("ocr_engine", platform_support.default_ocr_engine()))

    # Кэш пути к Tesseract
    _tesseract_cmd_cache = None

    @classmethod
    def get_tesseract_cmd(cls):
        from component_runtime import managed_runtime
        runtime = managed_runtime('tesseract')
        if runtime:
            return runtime['command'][0]
        if cls._tesseract_cmd_cache and os.path.isfile(cls._tesseract_cmd_cache):
            return cls._tesseract_cmd_cache

        tess_cmd = platform_support.system_tesseract_command()
        app_root = get_portable_dir()
        local_root = os.path.join(app_root, "ocr", "tesseract")

        if not platform_support.IS_WINDOWS:
            if platform_support.IS_MAC:
                from macos_tesseract import managed_command
                tess_cmd = managed_command(local_root) or tess_cmd
            cls._tesseract_cmd_cache = tess_cmd or None
            return tess_cmd

        # 1) Check direct path
        direct_cmd = os.path.join(local_root, "tesseract.exe")
        if os.path.exists(direct_cmd):
            cls._tesseract_cmd_cache = direct_cmd
            return direct_cmd

        # 2) Recursive search
        for root_dir, _dirs, files in os.walk(local_root):
            if "tesseract.exe" in files:
                result = os.path.join(root_dir, "tesseract.exe")
                cls._tesseract_cmd_cache = result
                return result

        # 3) Standard paths
        if not tess_cmd:
            standard_paths = [
                r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
                os.path.join(os.path.expanduser("~"), "AppData", "Local", "Tesseract-OCR", "tesseract.exe"),
            ]
            for path in standard_paths:
                if os.path.exists(path):
                    cls._tesseract_cmd_cache = path
                    return path

        cls._tesseract_cmd_cache = tess_cmd
        return tess_cmd

    @staticmethod
    def _open_windows_language_settings():
        try:
            if sys.platform == "win32":
                os.startfile("ms-settings:regionlanguage")
                return True
        except Exception as e:
            logging.warning(f"Failed to open Windows language settings: {e}")
        return False

    @staticmethod
    def _apply_message_box_theme(msg, theme):
        if is_dark_theme(theme):
            msg.setStyleSheet("""
                QMessageBox {
                    background-color: #111216;
                    color: #eee7f5;
                }
                QMessageBox QLabel {
                    color: #eee7f5;
                    font-size: 13px;
                    line-height: 1.35;
                }
                QPushButton {
                    background-color: #7A5FA1;
                    color: #eee7f5;
                    border: 1px solid #9b7fca;
                    border-radius: 7px;
                    padding: 7px 16px;
                    min-width: 110px;
                }
                QPushButton:hover {
                    background-color: #8B70B2;
                }
            """)
        else:
            msg.setStyleSheet("""
                QMessageBox {
                    background-color: #ffffff;
                    color: #202124;
                }
                QMessageBox QLabel {
                    color: #202124;
                    font-size: 13px;
                    line-height: 1.35;
                }
                QPushButton {
                    background-color: #7A5FA1;
                    color: #eee7f5;
                    border: none;
                    border-radius: 7px;
                    padding: 7px 16px;
                    min-width: 110px;
                }
                QPushButton:hover {
                    background-color: #8B70B2;
                }
            """)

    def _show_windows_ocr_missing_notice(self, language_code, win_lang_tag, fallback_available):
        if language_code == "universal":
            return

        notice_key = (language_code, win_lang_tag, bool(fallback_available), bool(_WINRT_AVAILABLE))
        if notice_key in _WINDOWS_OCR_MISSING_NOTICE_SHOWN:
            return
        _WINDOWS_OCR_MISSING_NOTICE_SHOWN.add(notice_key)

        config = get_cached_ocr_config()
        interface_lang = config.get("interface_language", "ru")
        language_name = language_display_name(language_code, interface_lang)
        available_tags = _get_available_windows_ocr_language_tags()

        logging.info(
            f"[OCR:{getattr(self, '_session_id', 'unknown')}] Showing Windows OCR missing notice; "
            f"language={language_code}, win_lang_tag={win_lang_tag}, fallback_available={fallback_available}, "
            f"winrt_available={_WINRT_AVAILABLE}, available_windows_ocr_languages={available_tags}"
        )

        msg = QMessageBox(self)
        msg.setWindowIcon(QtGui.QIcon(resource_path("icons/icon.ico")))
        msg.setIcon(QMessageBox.Information if fallback_available else QMessageBox.Warning)
        msg.setWindowFlag(QtCore.Qt.WindowStaysOnTopHint, True)
        try:
            msg.setWindowFlag(QtCore.Qt.WindowContextHelpButtonHint, False)
        except Exception:
            pass

        msg.setWindowTitle(ocr_ui_text(interface_lang, "win_missing_title"))
        if not _WINRT_AVAILABLE:
            msg.setText(ocr_ui_text(interface_lang, "win_unavailable"))
            details = ocr_ui_text(interface_lang, "win_components")
        else:
            msg.setText(
                ocr_ui_text(interface_lang, "win_unsupported", language=language_name, tag=win_lang_tag)
            )
            details = ocr_ui_text(interface_lang, "win_pack")
        if fallback_available:
            details += "\n\n" + ocr_ui_text(interface_lang, "win_continue")
        else:
            details += "\n\n" + ocr_ui_text(interface_lang, "win_stopped")
        open_text = ocr_ui_text(interface_lang, "open_windows")
        continue_text = ocr_ui_text(interface_lang, "continue_tesseract")
        close_text = ocr_ui_text(interface_lang, "close")

        msg.setInformativeText(details)
        open_btn = msg.addButton(open_text, QMessageBox.ActionRole)
        if fallback_available:
            msg.addButton(continue_text, QMessageBox.AcceptRole)
        else:
            msg.addButton(close_text, QMessageBox.RejectRole)
        self._apply_message_box_theme(msg, config.get("theme", "Темная"))
        msg.exec_()

        if msg.clickedButton() == open_btn:
            self._open_windows_language_settings()

    @staticmethod
    def _configure_tesseract_data(tess_cmd, tess_lang):
        return _configure_installed_tesseract_data(tess_cmd, tess_lang)

    # Сохраняем ссылку на данные изображения, чтобы QImage не потерял буфер
    _ocr_image_data = None

    def _select_target_screen_for_rect(self, global_rect):
        center = global_rect.center()
        screen = QApplication.screenAt(center)
        if screen is not None:
            return screen, "center"
        for candidate in QApplication.screens():
            if candidate.geometry().intersects(global_rect):
                return candidate, "intersects"
        return self._active_screen or self.screen or QApplication.primaryScreen(), "fallback"

    def _grab_screenshot_region(self, target_screen, global_rect):
        session_id = getattr(self, "_session_id", "unknown")
        if target_screen is None:
            logging.error(f"[OCR:{session_id}] Cannot grab screenshot: target_screen is None")
            return QtGui.QPixmap(), "", QtCore.QRect()

        screen_geo = target_screen.geometry()
        clipped_global_rect = global_rect.intersected(screen_geo)
        if clipped_global_rect.isNull() or clipped_global_rect.width() <= 0 or clipped_global_rect.height() <= 0:
            logging.error(
                f"[OCR:{session_id}] Cannot grab screenshot: selected rect outside target screen; "
                f"global=({_rect_to_text(global_rect)}), screen=({_rect_to_text(screen_geo)})"
            )
            return QtGui.QPixmap(), "", QtCore.QRect()

        if clipped_global_rect != global_rect:
            logging.warning(
                f"[OCR:{session_id}] Selection clipped to target screen; original=({_rect_to_text(global_rect)}), "
                f"clipped=({_rect_to_text(clipped_global_rect)}), screen=({_rect_to_text(screen_geo)})"
            )

        local_rect = QtCore.QRect(clipped_global_rect)
        local_rect.translate(-screen_geo.x(), -screen_geo.y())
        # Always pass screen-local coordinates. Windows and X11 add the screen
        # origin internally, Cocoa does so in grab_qt_display. A second attempt
        # with desktop coordinates could read pixels from a different monitor.
        started = time.perf_counter()
        pixmap = grab_screen_pixmap(target_screen, *local_rect.getRect())
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        logging.info(
            f"[OCR:{session_id}] grabWindow request=({_rect_to_text(local_rect)}), "
            f"screen=({_screen_to_text(target_screen)}), elapsed_ms={elapsed_ms:.1f}, "
            f"null={pixmap.isNull()}, pixmap={pixmap.width()}x{pixmap.height()}, "
            f"pixmap_dpr={pixmap.devicePixelRatio():.3f}"
        )
        return pixmap, "" if pixmap.isNull() else "screen-local", clipped_global_rect

    def _run_tesseract_ocr_image(self, pil_image, tess_lang, context):
        tess_cmd = self.get_tesseract_cmd()
        if not tess_cmd:
            logging.error(f"[OCR:{self._session_id}] Tesseract executable not found for {context}.")
            return None
        return _run_tesseract_ocr_image_with_cmd(
            pil_image,
            tess_cmd,
            tess_lang,
            context,
            getattr(self, "_session_id", "unknown"),
        )

    @staticmethod
    def _score_tesseract_text(text):
        return _score_recognized_text(text)

    def _recognize_preprocessed_with_tesseract(self, pil_image, language_code, context):
        return self._recognize_tesseract_variants([("primary", pil_image)], language_code, context)

    def _recognize_tesseract_variants(self, pil_variants, language_code, context):
        tess_cmd = self.get_tesseract_cmd()
        tess_lang = tesseract_language_code(language_code)
        return _recognize_tesseract_variants_with_cmd(
            pil_variants,
            tess_cmd,
            tess_lang,
            context,
            getattr(self, "_session_id", "unknown"),
        )

    def _start_tesseract_worker(self, pil_variants, language_code, context, session_id, *, word_image=None, batch_area=False, smart_image=None):
        tess_cmd = self.get_tesseract_cmd()
        if not tess_cmd:
            logging.error(f"[OCR:{session_id}] Tesseract executable not found for async context={context}.")
            self.handle_ocr_result("", session_id)
            return

        self.ocr_worker = TesseractOCRWorker(
            pil_variants,
            language_code,
            tess_cmd,
            context,
            session_id,
        )
        if smart_image is not None:
            self.ocr_worker.smart_image = smart_image
        if word_image is not None:
            if _BAND_READER:
                self.ocr_worker.band_image = word_image
            else:
                self.ocr_worker.word_image = word_image
        self.ocr_worker.batch_area = batch_area
        _launch_area_worker(self, session_id)

    def _start_rapidocr_worker(self, pil_variants, context, session_id, language_code='en', *, word_image=None, smart_image=None):
        self.ocr_worker = RapidOCRWorker(
            pil_variants,
            context,
            session_id,
        )
        self.ocr_worker.language_code = language_code
        if smart_image is not None:
            self.ocr_worker.smart_image = smart_image
        if word_image is not None:
            if _BAND_READER:
                self.ocr_worker.band_image = word_image
            else:
                self.ocr_worker.word_image = word_image
        _launch_area_worker(self, session_id, status=True)

    def _start_easyocr_worker(self, pil_variants, language_code, context, session_id):
        worker_class = AppleVisionOCRWorker if self.get_ocr_engine().lower() == "apple vision" else EasyOCRWorker
        self.ocr_worker = worker_class(
            pil_variants,
            language_code,
            context,
            session_id,
        )
        _launch_area_worker(self, session_id, status=True)

    def _persist_failed_ocr_artifacts(self, reason):
        if not _ocr_debug_artifacts_enabled():
            return
        session_id = getattr(self, "_session_id", "unknown")
        saved = []
        try:
            raw_capture = getattr(self, "_last_ocr_raw_capture", None)
            raw_path = _save_pixmap_debug(raw_capture, session_id, f"failed_{reason}_raw_capture", force=True)
            if raw_path:
                saved.append(raw_path)
            for label, image in getattr(self, "_last_ocr_pil_variants", []) or []:
                path = _save_pil_debug(image, session_id, f"failed_{reason}_{label}", force=True)
                if path:
                    saved.append(path)
            logging.warning(
                f"[OCR:{session_id}] OCR failure artifacts saved; reason={reason}, "
                f"count={len(saved)}, meta={getattr(self, '_last_ocr_capture_meta', {})}, files={saved}"
            )
        except Exception as e:
            logging.warning(f"[OCR:{session_id}] Could not persist failed OCR artifacts: {e}")

    def capture_and_copy(self, rect):
        session_id = getattr(self, "_session_id", "unknown")
        # rect — в локальных координатах overlay-виджета
        global_top_left = self.mapToGlobal(rect.topLeft())
        global_bottom_right = self.mapToGlobal(rect.bottomRight())
        global_rect = QtCore.QRect(global_top_left, global_bottom_right)

        logging.info(
            f"[OCR:{session_id}] capture_and_copy start; "
            f"local_rect=({_rect_to_text(rect)}), global_rect=({_rect_to_text(global_rect)}), "
            f"overlay=({_rect_to_text(self.geometry())})"
        )

        # Находим экран, содержащий центр выделенной области
        target_screen, screen_reason = self._select_target_screen_for_rect(global_rect)
        dpr = target_screen.devicePixelRatio() if target_screen is not None else 1.0
        logging.info(
            f"[OCR:{session_id}] target screen selected by {screen_reason}; "
            f"center=({_point_to_text(global_rect.center())}), screen={_screen_to_text(target_screen)}"
        )
        screenshot = QtGui.QPixmap()
        grab_attempt = ""
        captured_global_rect = global_rect
        if self._frozen_background is not None and not self._frozen_background.isNull():
            ratio = float(self._frozen_background.devicePixelRatioF() or 1.0)
            bounds = QtCore.QRect(0, 0, round(self._frozen_background.width() / ratio),
                                 round(self._frozen_background.height() / ratio))
            frozen_rect = rect.intersected(bounds)
            if not frozen_rect.isNull() and frozen_rect.width() > 0 and frozen_rect.height() > 0:
                screenshot = crop_frozen_pixmap(self._frozen_background, frozen_rect)
                grab_attempt = "frozen-background"
                logging.info(
                    f"[OCR:{session_id}] Captured from frozen background; "
                    f"request=({_rect_to_text(rect)}), clipped=({_rect_to_text(frozen_rect)}), "
                    f"pixmap={screenshot.width()}x{screenshot.height()}"
                )
            else:
                logging.warning(
                    f"[OCR:{session_id}] Frozen background capture skipped; "
                    f"selection outside frozen pixmap: rect=({_rect_to_text(rect)}), "
                    f"frozen_rect=({_rect_to_text(self._frozen_background.rect())})"
                )
        if screenshot.isNull():
            screenshot, grab_attempt, captured_global_rect = self._grab_screenshot_region(target_screen, global_rect)

        if self._ignore_ocr_results is True or session_id != self._session_id:
            return
        if screenshot.isNull():
            logging.error(f"[OCR:{session_id}] Failed to grab screenshot (result is null)")
            self._allow_capture_retry(rect)
            return

        if self.mode == "translate":
            from capture_regions import encode_area
            self._result_area = encode_area(captured_global_rect, target_screen)
            # This shortcut remembers geometry only for the lifetime of the app.
            # Cross-session memory still requires the existing explicit opt-in.
            QApplication.instance()._last_translation_region = self._result_area
        # Debug snapshots can otherwise keep the full colour capture and all
        # preprocessing variants alive for the lifetime of a network request.
        keep_diagnostics = _ocr_debug_artifacts_enabled()
        self._last_ocr_raw_capture = screenshot if keep_diagnostics else None
        notify_current_activity('busy', f'ocr:{id(self)}')
        self._last_ocr_capture_meta = {
            "local_rect": _rect_to_text(rect),
            "global_rect": _rect_to_text(global_rect),
            "grab_attempt": grab_attempt,
            "target_screen": _screen_to_text(target_screen),
            "frozen": grab_attempt == "frozen-background",
        }
        if keep_diagnostics:
            _save_pixmap_debug(screenshot, session_id, "raw_capture")

        raw_qimage = screenshot.toImage()
        orig_w, orig_h = raw_qimage.width(), raw_qimage.height()
        logging.info(
            f"[OCR:{session_id}] Captured qimage={orig_w}x{orig_h}; screen_dpr={dpr:.3f}; "
            f"pixmap_dpr={screenshot.devicePixelRatio():.3f}; attempt={grab_attempt}; "
            f"captured_global=({_rect_to_text(captured_global_rect)}), qimage_format={raw_qimage.format()}"
        )

        # ===== PIL-обработка для улучшения качества OCR =====
        from PIL import Image, ImageEnhance, ImageOps, ImageStat

        # QImage → PIL (через копирование данных для безопасности)
        qimg_rgba = raw_qimage.convertToFormat(QtGui.QImage.Format_RGBA8888)
        ptr = qimg_rgba.constBits()
        ptr.setsize(qimg_rgba.byteCount())
        pil_image = Image.frombuffer(
            "RGBA", (qimg_rgba.width(), qimg_rgba.height()),
            bytes(ptr), "raw", "RGBA", 0, 1
        )
        del ptr, qimg_rgba

        from api_providers import VISION_ENGINES
        ocr_engine_type = self.get_ocr_engine().lower()
        api_engine = {name.lower(): key for name, key in VISION_ENGINES.items()}.get(ocr_engine_type)
        if api_engine:
            from api_ocr import ApiOCRWorker
            source, target = self._current_translate_pair() if self.mode == 'translate' else (
                _combo_data_to_ocr_language(self.lang_combo.currentData(), 'en'), None)
            self._api_translation = None
            from api_providers import profile
            api_config = getattr(self, '_capture_config', None)
            if api_config is None:
                api_config = get_cached_ocr_config()
            self._api_translation_engine = (api_engine if target and profile(api_engine, api_config)['direct']
                                            else api_config.get('translator_engine', 'google'))
            self._api_language_pair = (source, target)
            self.ocr_worker = ApiOCRWorker(api_engine, pil_image, source, target, api_config)
            _launch_area_worker(self, session_id, api=True)
            return

        # The proof needs the original opaque pixels, before normalizing or resizing.
        word_image = None
        band_capture = _band_capture(self.mode, keep_diagnostics)
        max_width = 1200 if (_SCREEN_READER or band_capture) and ocr_engine_type in {"rapidocr", "rapid"} else 800
        if ocr_engine_type in {"rapidocr", "rapid", "tesseract"} and pil_image.width <= max_width and pil_image.height <= 220:
            from api_providers import _ARABIC_PIXELS
            if _ARABIC_PIXELS or _SCREEN_READER or band_capture:
                word_image = pil_image

        def pil_l_to_qimage(image):
            image = image.convert('L')
            data = image.tobytes()
            qimg = QtGui.QImage(data, image.width, image.height, image.width, QtGui.QImage.Format_Grayscale8)
            return qimg.copy()

        deferred = (word_image is not None and (_SCREEN_READER or _BAND_READER) and not keep_diagnostics
                    and ocr_engine_type in {"rapidocr", "rapid"})
        local_bands = band_capture and pil_image.width <= 1200 and pil_image.height <= 220
        win_deferred = local_bands and ocr_engine_type in ("windows", "windows ocr")
        tess_deferred = local_bands and ocr_engine_type == "tesseract" and word_image is not None
        ocr_pil_variants = [] if deferred or win_deferred or tess_deferred else _area_variants(
            pil_image, session_id, keep_diagnostics)
        self._last_ocr_pil_variants = list(ocr_pil_variants) if keep_diagnostics else []

        combo_data = self.lang_combo.currentData()
        language_code = _combo_data_to_ocr_language(combo_data, "ru")
        self.current_language = language_code

        # Сохраняем выбранный язык в конфигурации
        config = get_cached_ocr_config()
        updates = {}
        if config.get("last_ocr_language") != language_code:
            updates["last_ocr_language"] = language_code
        if self.mode == "translate":
            source_code, target_code = self._current_translate_pair()
            self.current_language = source_code
            self.current_target_language = target_code
            language_code = source_code
            if self._temporary_pair == (source_code, target_code):
                updates.clear()
            else:
                updates["last_ocr_language"] = language_code
                updates["ocr_translate_source_language"] = source_code
                updates["ocr_translate_target_language"] = target_code
        if updates:
            _write_ocr_config_updates(updates)

        # Determine which OCR engine to use
        logging.info(
            f"[OCR:{session_id}] Using OCR engine: {ocr_engine_type.upper()}; "
            f"mode={self.mode}, ocr_language={language_code}, "
            f"translate_pair={self._current_translate_pair() if self.mode == 'translate' else None}"
        )

        include_pixels = (band_capture or (_ARABIC_PIXELS and language_code == 'ar') or
                          (_SCREEN_READER and language_code in _SCREEN_LANGUAGES and language_code != 'ar')) if word_image is not None else False
        word_options = {"word_image": word_image} if include_pixels else {}
        if (_smart_ocr_enabled() and not include_pixels and not keep_diagnostics and self.mode == 'translate'
                and ((language_code in ('en', 'ru') and ocr_engine_type in ('tesseract', 'rapidocr', 'rapid'))
                     or (language_code == 'ar' and ocr_engine_type in ('rapidocr', 'rapid', 'tesseract') and sys.platform == 'win32'))
                and (sys.platform == 'win32' or ocr_engine_type == 'tesseract')
                and pil_image.width <= 800 and pil_image.height <= 170):
            word_options['smart_image'] = pil_image
        if ocr_engine_type == "tesseract":
            # Пробуем несколько подготовленных вариантов: один фильтр часто спасает один кейс и ломает другой.
            tess_variants = [(label, image.convert('L') if image.mode != 'L' else image) for label, image in ocr_pil_variants]
            if not include_pixels and _batch_area_enabled(self.mode, keep_diagnostics, language_code, pil_image):
                word_options["batch_area"] = True
            self._start_tesseract_worker(tess_variants, language_code, "primary", session_id, **word_options)
            return  # Не использовать Windows OCR ниже

        if ocr_engine_type in {"rapidocr", "rapid"}:
            if deferred and not include_pixels:
                ocr_pil_variants = _area_variants(pil_image, session_id)
            rapid_variants = None if deferred and include_pixels else [
                (label, image.convert("RGB") if image.mode != "RGB" else image)
                for label, image in ocr_pil_variants
            ]
            self._start_rapidocr_worker(rapid_variants, "primary", session_id, language_code=language_code, **word_options)
            return  # RapidOCR сам делает text detection + recognition и возвращает confidence

        if ocr_engine_type in {"easyocr", "easy", "apple vision"}:
            easy_variants = [
                (label, image.convert("RGB") if image.mode != "RGB" else image)
                for label, image in ocr_pil_variants
            ]
            self._start_easyocr_worker(easy_variants, language_code, "primary", session_id)
            return  # EasyOCR использует выбранный язык + английский fallback для смешанного текста

        # По умолчанию используем Windows OCR (без PIL)
        use_universal = (language_code == "universal")
        if use_universal:
            logging.info(f"[OCR:{session_id}] Running Windows OCR in UNIVERSAL mode (auto-detect language)")
        else:
            logging.info(f"[OCR:{session_id}] Running Windows OCR for language: {language_code.upper()}")
            win_lang_tag = windows_ocr_tag(language_code)
            windows_engine = _get_windows_ocr_engine(win_lang_tag)
            if windows_engine is None:
                self._show_windows_ocr_missing_notice(language_code, win_lang_tag, fallback_available=False)
                self.handle_ocr_result("", session_id)
                return

        if win_deferred and (use_universal or language_code not in ('en', 'ru')):
            win_deferred = False
            ocr_pil_variants = _area_variants(pil_image, session_id)
        windows_qimage_attempts = [("raw", raw_qimage)]
        for variant_label, variant_pil in ocr_pil_variants:
            windows_qimage_attempts.append((variant_label, pil_l_to_qimage(variant_pil)))

        bitmap_attempts = []
        for attempt_label, attempt_qimage in windows_qimage_attempts:
            attempt_qimage = _limit_qimage_for_windows_ocr(attempt_qimage, session_id, attempt_label)
            bitmap = qimage_to_softwarebitmap(attempt_qimage)
            logging.debug(f"[OCR:{session_id}] SoftwareBitmap created for {attempt_label}: {bitmap}")
            if bitmap is not None:
                bitmap_attempts.append((attempt_label, bitmap))

        if not bitmap_attempts and win_deferred:
            win_deferred = False
            _finish_windows_views(bitmap_attempts, pil_image, session_id, lambda: False)
        if not bitmap_attempts:
            logging.error(f"[OCR:{session_id}] Could not create a Windows OCR bitmap")
            self.handle_ocr_result("", session_id)
            return

        self.ocr_worker = OCRWorker(
            bitmap_attempts[0][1],
            language_code,
            use_universal=use_universal,
            attempts=bitmap_attempts,
            session_id=session_id,
        )

        if win_deferred:
            self.ocr_worker.band_image = pil_image
        _launch_area_worker(self, session_id, status=True)

    def _handle_api_ocr_result(self, result, session_id):
        if self._ignore_ocr_results or session_id != self._session_id:
            return
        self._api_translation = result
        self.handle_ocr_result(result.source, session_id)

    def _handle_api_ocr_error(self, error, session_id):
        if self._ignore_ocr_results or session_id != self._session_id:
            return
        self._ocr_in_progress = False
        self._ocr_worker_session_id = None
        notify_current_activity('error', f'ocr:{id(self)}')
        self.hide()
        lang = get_cached_ocr_config().get('interface_language', 'en')
        QMessageBox.warning(None, ocr_ui_text(lang, 'translation_failed'), error)
        self.close()

    def handle_ocr_result(self, text, session_id=None):
        handling = pending = False
        try:
            current_session = getattr(self, "_session_id", "unknown")
            expected_session = getattr(self, "_ocr_worker_session_id", None)
            if self._ignore_ocr_results or (session_id is not None and session_id != current_session):
                logging.info(
                    f"[OCR:{current_session}] Ignoring stale OCR result; "
                    f"result_session={session_id}, expected={expected_session}, ignore={self._ignore_ocr_results}"
                )
                return
            if expected_session is not None and session_id is not None and session_id != expected_session:
                logging.info(
                    f"[OCR:{current_session}] Ignoring OCR result for inactive worker session; "
                    f"result_session={session_id}, expected={expected_session}"
                )
                return
            if getattr(self, "_area_translation_worker", None) is not None:
                return  # A duplicate OCR signal must not restart the translation.
            handling = True
            self._handling_ocr_result = True
            logging.info(
                f"[OCR:{getattr(self, '_session_id', 'unknown')}] handle_ocr_result; "
                f"text_len={len(text or '')}, preview={_text_preview(text)}"
            )
            success = self._handle_ocr_result_inner(text)
            pending = success is _AREA_TRANSLATION_PENDING
            if not pending:
                notify_current_activity('success' if success else 'error', f'ocr:{id(self)}')
        except Exception as e:
            notify_current_activity('error', f'ocr:{id(self)}')
            _log_ocr_exception(f"[OCR:{getattr(self, '_session_id', 'unknown')}] Critical error in handle_ocr_result", e)
            # Гарантированно закрываем оверлей при любом краше
            try:
                self.close()
            except Exception:
                pass
        finally:
            if handling:
                self._handling_ocr_result = False
                if not pending:
                    self._ocr_in_progress = False
                    self._ocr_worker_session_id = None
                    self._ocr_status_text = ""

    def _cancel_area_translation(self):
        worker = getattr(self, "_area_translation_worker", None)
        self._area_translation_worker = None
        self._api_translation = None
        if worker is not None:
            worker.cancel()
            worker.deleteLater()

    def _start_area_translation(self, text, source_code, target_code):
        self._cancel_area_translation()
        config = get_cached_ocr_config()
        worker = _AreaTranslationJob(
            self, text, source_code, target_code,
            getattr(self, "_capture_translator", None) or config.get("translator_engine", "Google"),
            getattr(self, "_session_id", "unknown"),
            request_config=getattr(self, '_capture_config', None),
        )
        self._area_translation_worker = worker
        self._ocr_in_progress = True
        self._ocr_status_text = ocr_ui_text(config.get("interface_language", "en"), "translate") + "…"
        self.update()
        worker.completed.connect(self._on_area_translation_finished)
        try:
            worker.start()
        except Exception:
            self._area_translation_worker = None
            worker.cancel()
            worker.deleteLater()
            raise
        return _AREA_TRANSLATION_PENDING

    @QtCore.pyqtSlot(object, object, object)
    def _on_area_translation_finished(self, worker, translated_text, error):
        if (worker is not getattr(self, "_area_translation_worker", None)
                or self._ignore_ocr_results
                or worker.session_id != getattr(self, "_session_id", None)):
            return
        self._area_translation_worker = None
        self._handling_ocr_result = True
        try:
            if error is not None:
                _log_ocr_exception(f"[OCR:{worker.session_id}] Translation error", error)
                self._present_area_translation_failure(worker, error)
                success = False
            else:
                success = self._present_area_translation(
                    worker.text, translated_text, worker.source_code, worker.target_code,
                    engine=worker.engine,
                )
            notify_current_activity('success' if success else 'error', f'ocr:{id(self)}')
        except Exception as exc:
            _log_ocr_exception(f"[OCR:{worker.session_id}] Translation result handling failed", exc)
            notify_current_activity('error', f'ocr:{id(self)}')
            self.close()
        finally:
            self._handling_ocr_result = False
            self._ocr_in_progress = False
            self._ocr_worker_session_id = None
            self._ocr_status_text = ""
            worker.deleteLater()

    @staticmethod
    def _result_owner():
        # A temporary settings host is a top-level window with the same title
        # as the main window. Qt can still enumerate it after close(), until
        # DeferredDelete also destroys all its children. Only parent results
        # to a live, application-wide host (including one hidden in the tray).
        return next((widget for widget in QApplication.topLevelWidgets()
                     if callable(getattr(widget, 'show_window_from_tray', None))
                     and getattr(widget, '_background_services', True)
                     and not getattr(widget, 'force_quit', False)), None)

    def _present_area_translation_failure(self, worker, error):
        """Keep successful OCR editable when a translation service fails."""
        from main import show_translation_dialog, doc_text
        from provider_catalog import provider_id, TRANSLATION_PROVIDERS
        from api_providers import ProviderError, display_error
        self.hide()
        config = get_cached_ocr_config()
        lang = config.get('interface_language', 'en')
        parent = ScreenCaptureOverlay._result_owner()
        dialog = show_translation_dialog(
            parent, '', auto_copy=False, lang=lang, theme=config.get('theme', 'Темная'),
            source_text=worker.text, source_lang=worker.source_code,
            target_lang=worker.target_code, result_mode='area')
        dialog.set_window_engine(worker.engine)
        dialog._engine_override = True
        dialog.auto_copy = bool(config.get('copy_translated_text', False))
        # A saved collapsed view must not hide the text that can be recovered.
        dialog._set_source_collapsed(False, resize_window=False)
        issue = getattr(error, 'issue', None)
        engine = provider_id(worker.engine)
        if issue is not None:
            dialog._set_status(issue.message(lang), provider_issue=issue)
        elif isinstance(error, ProviderError):
            dialog._set_status(display_error(error, lang))
        else:
            name = next((name for key, name, _kind in TRANSLATION_PROVIDERS if key == engine), str(worker.engine))
            advice = ('provider_unavailable_online' if engine in {'google', 'lingva', 'mymemory', 'libretranslate'}
                      else 'provider_unavailable_generic')
            dialog._set_status(f"{name}: {doc_text(lang, advice)}")
        self.close()

    def _present_area_translation(self, text, translated_text, source_code, target_code, *, engine=None):
        """Present a completed response only on the GUI thread."""
        session_id = getattr(self, "_session_id", "unknown")
        if not translated_text:
            logging.warning(f"[OCR:{session_id}] Translation returned empty result")
            self.close()
            return False
        logging.info(
            f"[OCR:{session_id}] Translation completed successfully; "
            f"len={len(translated_text)}, preview={_text_preview(translated_text)}"
        )
        config = get_cached_ocr_config()
        theme = config.get("theme", "Темная")
        lang = config.get("interface_language", "ru")
        auto_copy = config.get("copy_translated_text", False)
        from main import result_window_hidden_for, show_translation_dialog, copy_result_text

        copy_failed = False
        if result_window_hidden_for(config, "area"):
            if copy_result_text(translated_text, config=config):
                save_translation_history(text, translated_text, target_code)
                self.close()
                return True
            copy_failed = True
            auto_copy = False

        self.hide()

        def open_dialog(copy=False, *, lang=lang, theme=theme):
            dialog = show_translation_dialog(
                ScreenCaptureOverlay._result_owner(), translated_text, auto_copy=copy, lang=lang, theme=theme,
                source_text=text, source_lang=source_code, target_lang=target_code,
                result_mode="area",
            )
            if engine is not None:
                dialog.set_window_engine(engine)
                dialog._engine_override = True
            if copy_failed:
                dialog._set_status(dialog.text['copy_failed'])

        area = getattr(self, '_result_area', None)
        compact = False
        if area and not copy_failed and config.get("area_result_compact") is True:
            from area_result import show_card
            compact = show_card(area, translated_text, config, open_dialog,
                                functools.partial(run_screen_capture, "translate", repeat=area))
        if not compact:
            open_dialog(auto_copy)
        save_translation_history(text, translated_text, target_code)
        self.close()
        return True

    def _handle_ocr_result_inner(self, text):
        session_id = getattr(self, "_session_id", "unknown")
        # An engine can return only layout whitespace for an empty region.
        # Keep valid OCR text unchanged, but never replace the clipboard or
        # announce successful copying for a result without visible content.
        if text and text.strip():
            if self.mode == "translate":
                source_code, target_code = self._current_translate_pair()
                logging.info(
                    f"[OCR:{session_id}] Translating from {source_code.upper()} to {target_code.upper()}; "
                    f"source_len={len(text)}"
                )
                api_result = getattr(self, '_api_translation', None)
                if api_result is not None and api_result.source == text:
                    source_code, target_code = self._api_language_pair
                    self._api_translation = None
                    return self._present_area_translation(
                        text, api_result.translation, source_code, target_code,
                        engine=self._api_translation_engine,
                    )
                return self._start_area_translation(text, source_code, target_code)
            else:
                try:
                    # Ленивый импорт для избежания циклического импорта
                    from main import copy_result_text
                    if not copy_result_text(text):
                        return False
                    logging.info(
                        f"[OCR:{session_id}] Recognized text copied; len={len(text)}, "
                        f"preview={_text_preview(text)}"
                    )
                    # НЕ сохраняем обычный текст в историю переводов!
                    self.close()
                    return True
                except Exception as e:
                    _log_ocr_exception(f"[OCR:{session_id}] OCR result handling error", e)
        else:
            logging.info(f"[OCR:{session_id}] OCR did not recognize text.")
            self._persist_failed_ocr_artifacts("empty_result")
            # Скрываем оверлей перед показом диалога ошибки
            self.hide()
            # Получаем тему из конфига
            config = get_cached_ocr_config()
            theme = config.get("theme", "Светлая")
            lang = config.get("interface_language", "en")

            msg = QMessageBox()
            msg.setWindowIcon(QtGui.QIcon(resource_path("icons/icon.ico")))
            msg.setIcon(QMessageBox.NoIcon)
            worker = getattr(self, "ocr_worker", None)
            failure_reason = getattr(worker, "failure_reason", "") if worker is not None else ""

            msg.setWindowTitle(ocr_ui_text(lang, "recognition_failed"))
            if failure_reason in {"rapidocr_unavailable", "easyocr_unavailable"}:
                engine = "RapidOCR" if failure_reason.startswith("rapid") else "EasyOCR"
                msg.setText(ocr_ui_text(lang, "engine_unavailable", engine=engine))
                msg.setInformativeText(ocr_ui_text(lang, "engine_unavailable_info", engine=engine))
            elif failure_reason in {
                "rapidocr_empty", "rapidocr_error", "low_rapidocr_confidence",
                "easyocr_empty", "easyocr_error", "low_easyocr_confidence",
            }:
                engine = "RapidOCR" if failure_reason.startswith("rapid") or "rapidocr" in failure_reason else "EasyOCR"
                msg.setText(ocr_ui_text(lang, "engine_unreliable", engine=engine))
                msg.setInformativeText(ocr_ui_text(lang, "engine_unreliable_info", engine=engine))
            elif failure_reason == "auto_low_confidence_or_empty":
                msg.setText(ocr_ui_text(lang, "auto_unreliable"))
                msg.setInformativeText(ocr_ui_text(lang, "auto_unreliable_info"))
            else:
                msg.setText(ocr_ui_text(lang, "not_recognized"))
                msg.setInformativeText(ocr_ui_text(lang, "not_recognized_info"))

            msg.setStandardButtons(QMessageBox.Ok)

            if is_dark_theme(theme):
                msg.setStyleSheet("""
                    QMessageBox {
                        background-color: #1a1a2e;
                    }
                    QMessageBox QLabel {
                        color: #eee7f5;
                        font-size: 14px;
                    }
                    QPushButton {
                        background-color: #7A5FA1;
                        color: #eee7f5;
                        border: none;
                        border-radius: 6px;
                        padding: 8px 24px;
                        min-width: 80px;
                        font-size: 14px;
                    }
                    QPushButton:hover {
                        background-color: #8B70B2;
                    }
                """)
            else:
                msg.setStyleSheet("""
                    QMessageBox {
                        background-color: #ffffff;
                    }
                    QMessageBox QLabel {
                        color: #333333;
                        font-size: 14px;
                    }
                    QPushButton {
                        background-color: #7A5FA1;
                        color: #eee7f5;
                        border: none;
                        border-radius: 6px;
                        padding: 8px 24px;
                        min-width: 80px;
                        font-size: 14px;
                    }
                    QPushButton:hover {
                        background-color: #8B70B2;
                    }
                """)

            msg.exec_()
            self.close()

def _is_gui_thread():
    app = QApplication.instance()
    return app is not None and QtCore.QThread.currentThread() == app.thread()


class _CaptureDispatcher(QtCore.QObject):
    @QtCore.pyqtSlot(object)
    def dispatch(self, callback):
        try:
            callback()
        except Exception:
            logging.exception("Could not start the queued screen capture")


_capture_dispatch_lock = threading.Lock()


def _queue_capture_outside_gui(callback):
    app = QApplication.instance()
    if app is None:
        if threading.current_thread() is threading.main_thread():
            return False  # The standalone entry point creates its own QApplication.
        logging.warning("A worker cannot start screen capture before the GUI is available")
        return True
    if QtCore.QThread.currentThread() == app.thread():
        return False
    with _capture_dispatch_lock:
        dispatcher = getattr(app, '_ocr_capture_dispatcher', None)
        if dispatcher is None:
            dispatcher = _CaptureDispatcher()
            dispatcher.moveToThread(app.thread())
            app._ocr_capture_dispatcher = dispatcher
    QtCore.QMetaObject.invokeMethod(dispatcher, 'dispatch', QtCore.Qt.QueuedConnection,
                                     QtCore.Q_ARG(object, callback))
    return True


def _cached_overlay(mode):
    """A Python reference may outlive its native widget during a display reset."""
    overlay = _OVERLAY_POOL.get(mode)
    if overlay is None:
        return None
    app = QApplication.instance()
    try:
        if app is not None and overlay.thread() == app.thread():
            return overlay
    except RuntimeError:
        pass
    _OVERLAY_POOL.pop(mode, None)
    logging.info("Discarded stale %s OCR overlay", mode)
    return None


def prepare_overlay(mode="ocr"):
    """Cache an overlay without ever constructing QWidget objects off-thread."""
    if not _is_gui_thread():
        logging.warning(
            "Skipped OCR overlay preparation outside QApplication's GUI thread; "
            "the overlay will be prepared by the queued GUI callback or lazily on first use"
        )
        return False
    try:
        if _cached_overlay(mode) is None:
            _OVERLAY_POOL[mode] = ScreenCaptureOverlay(mode, defer_show=True)
        return True
    except Exception:
        _OVERLAY_POOL[mode] = None
        logging.exception(f"Could not prepare {mode} OCR overlay")
        return False

def _safe_prepare_overlay(mode, generation):
    """Keep the widget cache warm only if capture ownership has not changed."""
    try:
        from mode_coordinator import idle_generation
        if (not QtCore.QCoreApplication.closingDown() and generation == idle_generation()
                and _capture_display_state(QApplication.primaryScreen()) is not None):
            prepare_overlay(mode)
    except Exception:
        # A queued timeout can race destruction of QApplication itself. Qt
        # must not receive an uncaught Python exception from this optional task.
        logging.exception("Skipped delayed preparation of %s OCR overlay", mode)

_ACTIVE_OVERLAYS = {}

def _close_active_overlays(except_mode=None):
    """Закрывает все активные оверлеи, кроме указанного режима."""
    for active_mode, overlay in list(_ACTIVE_OVERLAYS.items()):
        if active_mode == except_mode or not overlay:
            continue
        try:
            # closeEvent cancels recognition even if a portal or modal
            # response currently has the owner hidden.
            overlay.close()
        except Exception:
            pass
        finally:
            if _ACTIVE_OVERLAYS.get(active_mode) is overlay:
                _ACTIVE_OVERLAYS[active_mode] = None


def stop_screen_capture_modes():
    """Close every area-selection overlay without starting another mode."""
    _close_active_overlays()

def get_or_show_overlay(mode="ocr", *, repeat=None):
    if getattr(QApplication.instance(), '_area_result_card', None) is not None:
        from area_result import close_card
        close_card()
    # Не допускаем одновременное существование панелей разных режимов
    _close_active_overlays(except_mode=mode)

    # Если оверлей уже активен для этого режима - закрываем его (toggle behavior)
    if _ACTIVE_OVERLAYS.get(mode):
        try:
            existing = _ACTIVE_OVERLAYS[mode]
            if existing and existing.isVisible():
                existing.close()
                _ACTIVE_OVERLAYS[mode] = None
                return  # Закрыли, больше ничего не делаем
            _ACTIVE_OVERLAYS[mode] = None
        except Exception:
            pass

    # Создаем или показываем оверлей
    ov = _cached_overlay(mode)
    _OVERLAY_POOL.pop(mode, None)
    if ov is None:
        ov = ScreenCaptureOverlay(mode, defer_show=True)
    # show_overlay can run a nested event loop. Register before entering it so
    # a second hotkey can stop this exact instance, even mid-capture.
    _ACTIVE_OVERLAYS[mode] = ov
    try:
        if repeat is not None:
            ov.show_overlay(repeat=repeat)
        else:
            ov.show_overlay()
    except Exception:
        if _ACTIVE_OVERLAYS.get(mode) is ov:
            _ACTIVE_OVERLAYS[mode] = None
        raise

def run_screen_capture(mode="ocr", *, repeat=False):
    if _queue_capture_outside_gui(functools.partial(run_screen_capture, mode, repeat=repeat)):
        return
    from mode_coordinator import release_mode, request_mode

    mode_name = f"capture:{mode}"
    stopped = False
    def stop_area():
        nonlocal stopped
        stopped = True
        stop_screen_capture_modes()

    if not request_mode(mode_name, stop_area) or stopped:
        return
    app = QApplication.instance()
    try:
        if app is None:
            app = QApplication([])
            install_qt_exception_guard()
            from window_appearance import install_window_appearance
            appearance_config = get_cached_ocr_config()
            from interface_direction import apply_interface_direction
            apply_interface_direction(appearance_config.get('interface_language', 'en'), application=True)
            install_window_appearance(app, appearance_config.get('ui_scale_percent', 100),
                                      appearance_config.get('theme', 'Темная'))
            app._native_dialog_frame_filter = NativeDialogFrameFilter(app)
            app.installEventFilter(app._native_dialog_frame_filter)
            logging.info("Запуск OCR приложения...")
            get_or_show_overlay(mode)
            app.exec_()
        elif repeat and mode == "translate":
            from capture_regions import memory_controls_enabled
            config = get_cached_ocr_config()
            region = repeat if isinstance(repeat, dict) else getattr(app, '_last_translation_region', None)
            if (not region and memory_controls_enabled(config, mode)
                    and config.get('remember_translate_area') is True):
                region = config.get('last_translate_area')
            get_or_show_overlay(mode, repeat=region)
        else:
            get_or_show_overlay(mode)
    except _CaptureRequestDeclined as exc:
        if not stopped:
            release_mode(mode_name)
        logging.info("Area capture stopped: %s", exc)
    except Exception:
        if not stopped:
            release_mode(mode_name)
        raise

def warm_up():
    # Pre-initialize OCR engines for common languages to reduce first-use latency
    try:
        _get_windows_ocr_engine("ru-RU")
        _get_windows_ocr_engine("en-US")
    except Exception:
        pass


# ============================================================
# Fullscreen Translate — OCR all text on screen and overlay translations
# ============================================================

def _bridged_screen_group(groups, candidates, closest, x, y, right_edge, bottom_edge):
    # A slightly lower middle word can arrive after both ends of a line.
    # Join its neighbors only for ordinary word spacing and aligned glyphs.
    left_neighbor = right_neighbor = None
    for index in candidates:
        _, left, right, top, bottom = groups[index]
        height = min(bottom - top, bottom_edge - y)
        if max(abs(y - top), abs(bottom_edge - bottom)) > height / 8:
            continue
        if 0 <= x - right <= height / 2 and (left_neighbor is None or right > groups[left_neighbor][2]):
            left_neighbor = index
        elif 0 <= left - right_edge <= height / 2 and (right_neighbor is None or left < groups[right_neighbor][1]):
            right_neighbor = index
    if closest == left_neighbor:
        return right_neighbor
    if closest == right_neighbor:
        return left_neighbor
    return None


def _group_screen_ocr_lines(lines_data, *, join_paragraphs=False):
    """Return stable visual lines, merging only fragments on the same baseline.

    Full-screen translation is a replacement layer, not a collection of
    floating translation cards.  Keeping separate OCR rows separate lets each
    translated row cover the exact source row underneath it.  Some engines do
    split one visual row into two fragments, so those fragments are merged only
    when they substantially overlap vertically and are separated by a small
    horizontal gap.
    """
    if join_paragraphs:
        from ocr_paragraphs import paragraph_blocks
        return paragraph_blocks(lines_data)
    lines = []
    for item in lines_data or []:
        if not isinstance(item, (list, tuple)) or len(item) < 5:
            continue
        try:
            x, y, width, height = (float(item[0]), float(item[1]), float(item[2]), float(item[3]))
        except (TypeError, ValueError, OverflowError):
            continue
        text = str(item[4] or "").strip()
        if not text or not all(math.isfinite(value) for value in (x, y, width, height)) or width <= 0 or height <= 0:
            continue
        lines.append((x, y, width, height, text))
    lines.sort(key=lambda item: (item[1], item[0]))

    groups = []
    active = []
    for line in lines:
        x, y, width, height, _text = line
        right_edge, bottom_edge = x + width, y + height
        best_group = None
        best_gap = None
        competing_groups = None
        # Finished baselines cannot match this or any following box. Cache
        # bounds instead of repeatedly scanning all members of every group.
        active = [index for index in active if groups[index][4] > y]
        for group_index in active:
            _members, left, right, top, bottom = groups[group_index]
            vertical_overlap = max(0.0, min(bottom_edge, bottom) - max(y, top))
            vertical_ratio = vertical_overlap / max(1.0, min(height, bottom - top))
            horizontal_gap = max(0.0, max(left, x) - min(right, right_edge))
            same_baseline = vertical_ratio >= 0.58
            close_fragment = horizontal_gap <= max(18.0, 1.25 * max(height, bottom - top))
            if not (same_baseline and close_fragment):
                continue
            if best_group is not None:
                if competing_groups is None:
                    competing_groups = [best_group]
                competing_groups.append(group_index)
            if best_gap is None or horizontal_gap < best_gap:
                best_group = group_index
                best_gap = horizontal_gap
        if best_group is None:
            active.append(len(groups))
            groups.append([[line], x, right_edge, y, bottom_edge])
        else:
            group = groups[best_group]
            group[0].append(line)
            if competing_groups:
                other_index = _bridged_screen_group(groups, competing_groups, best_group, x, y, right_edge, bottom_edge)
                if other_index is not None:
                    members, left, right, top, bottom = groups[other_index]
                    group[0].extend(members)
                    members.clear()
                    active.remove(other_index)
                    x, right_edge = min(x, left), max(right_edge, right)
                    y, bottom_edge = min(y, top), max(bottom_edge, bottom)
            group[1] = min(group[1], x)
            group[2] = max(group[2], right_edge)
            group[3] = min(group[3], y)
            group[4] = max(group[4], bottom_edge)

    blocks = []
    from ocr_text_layout import inline_reading_order
    for group, min_x, max_x, min_y, max_y in groups:
        if not group:
            continue
        ordered = inline_reading_order(group, position=lambda item: item[0],
                                       text=lambda item: item[4])
        text = positioned_line_text(ordered)
        blocks.append((min_x, min_y, max_x - min_x, max_y - min_y, text))
    blocks.sort(key=lambda item: (item[1], item[0]))
    return blocks


def _split_marked_screen_translation(translated, count):
    marker_re = re.compile(r"\[\[\[\s*CXT(\d{4})\s*\]\]\]", re.IGNORECASE)
    matches = list(marker_re.finditer(str(translated or "")))
    if len(matches) != count:
        return None
    result = [""] * count
    seen = set()
    for index, match in enumerate(matches):
        block_index = int(match.group(1))
        if block_index < 0 or block_index >= count or block_index in seen:
            return None
        seen.add(block_index)
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(translated)
        result[block_index] = str(translated[start:end]).strip()
    if seen != set(range(count)) or any(not value for value in result):
        return None
    return result


def _translate_screen_with_engine(texts, source_code, target_code, engine, cancel_callback, *, request_config=None):
    """Keep the chosen connection and rejected endpoints bound to this frame."""
    from translater import translate_text, _TranslationCache
    options = dict(engine=engine, cancel_callback=cancel_callback)
    if len(texts) > 1:
        options['_context'] = _TranslationCache(source_code, target_code, config=request_config)
    elif request_config is not None:
        options['request_config'] = request_config
    translate = functools.partial(translate_text, **options)
    return _translate_screen_texts(texts, translate, source_code, target_code, engine)


def _translate_screen_texts(texts, translate_func, source_code, target_code, engine=None):
    """Translate blocks in one request while preserving mapping; safely fall back per block."""
    values = [str(text or "").strip() for text in texts]
    if not values:
        return []

    def translate_chunk(chunk):
        if len(chunk) == 1:
            return [str(translate_func(chunk[0], source_code, target_code) or "").strip()]
        marked = "\n".join(
            f"[[[CXT{index:04d}]]]\n{text}"
            for index, text in enumerate(chunk)
        )
        translated = translate_func(marked, source_code, target_code)
        mapped = _split_marked_screen_translation(translated, len(chunk))
        if mapped is not None:
            return mapped
        logging.warning("Fullscreen translation did not preserve block markers; retrying blocks separately")
        return [
            str(translate_func(text, source_code, target_code) or "").strip()
            for text in chunk
        ]

    # Keep markers attached to labels across the scalar provider's chunker.
    # One oversize label travels alone, with no markers to split or translate.
    from provider_catalog import provider_id
    from translation_chunks import ARGOS_CHAR_LIMIT, PROVIDER_BYTE_LIMITS
    provider = provider_id(engine)
    byte_limit = PROVIDER_BYTE_LIMITS.get(provider)
    limit = byte_limit or (ARGOS_CHAR_LIMIT if provider == 'argos' else 3500)
    marker_cost = len('[[[CXT0000]]]\n')
    translated_values = []
    chunk = []
    chunk_length = 0
    for value in values:
        cost = marker_cost + (len(value.encode('utf-8')) if byte_limit else len(value))
        if chunk and (len(chunk) >= 24 or chunk_length + 1 + cost > limit):
            translated_values.extend(translate_chunk(chunk))
            chunk = []
            chunk_length = 0
        chunk_length += cost + (1 if chunk else 0)
        chunk.append(value)
    if chunk:
        translated_values.extend(translate_chunk(chunk))
    return translated_values


class _MissingTesseractLanguage(RuntimeError):
    def __init__(self, tess_code):
        self.tess_code = tess_code
        super().__init__(f'Tesseract language is not installed: {tess_code}')


def _recognize_image_layout(image, engine, language_code, *, cancel_check=None):
    """Return positioned text for non-WinRT fullscreen OCR engines."""
    if engine == "apple vision":
        from macos_ocr import recognize_image
        items = recognize_image(image, language_code, cancel_check=cancel_check)
    elif engine == "tesseract":
        if cancel_check and cancel_check():
            return []
        command = ScreenCaptureOverlay.get_tesseract_cmd()
        if not command:
            raise RuntimeError("Tesseract is not installed.")
        language = tesseract_language_code(language_code)
        data_dir = _configure_installed_tesseract_data(command, language)
        if not data_dir:
            raise _MissingTesseractLanguage(language)
        from component_runtime import tesseract_generation, tesseract_lease, recognize_tesseract, tesseract_row_options
        generation = tesseract_generation(command)
        try:
            if generation:
                with tesseract_lease(command):
                    data = recognize_tesseract(image, command, generation[1] / 'runtime/tessdata',
                                               language, 3, positions=True, cancel_check=cancel_check)
            else:
                import pytesseract
                _configure_pytesseract_system_environment(pytesseract)
                with _tesseract_model_scope(data_dir, command, cancel_check):
                    data = _system_tesseract_positions(pytesseract, image, language, timeout=60,
                                                       config=" ".join(tesseract_row_options(language)))
        except Exception:
            if cancel_check and cancel_check():
                return []
            raise
        if cancel_check and cancel_check():
            return []
        groups = {}
        for index, text in enumerate(data["text"]):
            if not str(text).strip():
                continue
            key = tuple(data[name][index] for name in ("block_num", "par_num", "line_num"))
            groups.setdefault(key, []).append(index)
        lines = []
        for indices in groups.values():
            left = min(data["left"][i] for i in indices)
            top = min(data["top"][i] for i in indices)
            right = max(data["left"][i] + data["width"][i] for i in indices)
            bottom = max(data["top"][i] + data["height"][i] for i in indices)
            words = ((data["left"][i], data["top"][i], data["width"][i], data["height"][i],
                      data["text"][i]) for i in indices)
            lines.append((left, top, right - left, bottom - top, positioned_line_text(words)))
        return lines
    else:
        response = _call_native_ocr_worker(
            {"engine": engine, "action": "recognize", "allow_download": False,
             "root_dir": _rapidocr_local_root() if engine == "rapidocr" else _easyocr_local_root(),
             "language_codes": easyocr_language_codes(language_code) if engine == "easyocr" else [],
             "language_code": language_code},
            pil_variants=[("fullscreen", image)], cancel_check=cancel_check)
        result = (response.get("results") or [{}])[0]
        if result.get("error"):
            raise RuntimeError(result["error"])
        items = result.get("items") or []
    lines = []
    for box, text, _confidence in items:
        bounds = ocr_box_bounds(box)
        if bounds is not None:
            left, top, right, bottom = bounds
            if right > left and bottom > top:
                lines.append((left, top, right - left, bottom - top, text))
    return lines


def _windows_ocr_lines_in_image(recognized, width, height):
    """Map WinRT's deskewed boxes back onto the original capture pixels.

    OcrResult.TextAngle rotates about the image center. Ignoring it shifts
    whole columns, even when Windows detects a small skew on a flat screen.
    https://learn.microsoft.com/uwp/api/windows.media.ocr.ocrresult.textangle
    """
    angle = float(getattr(recognized, "text_angle", None) or 0)
    if not math.isfinite(angle):
        angle = 0
    transform = QtGui.QTransform()
    transform.translate(width / 2.0, height / 2.0)
    transform.rotate(angle)
    transform.translate(-width / 2.0, -height / 2.0)
    lines = []
    for text, words in windows_ocr_lines(recognized.lines):
        rects = windows_word_rects(words)
        if not rects:
            continue
        boxes = []
        for rect in rects:
            boxes.append(transform.mapRect(QtCore.QRectF(rect.x, rect.y, rect.width, rect.height)))
        bounds = QtCore.QRectF(boxes[0])
        for box in boxes[1:]:
            bounds = bounds.united(box)
        text = text.strip()
        if text:
            lines.append((*bounds.getRect(), text))
    logging.info("Windows OCR layout: angle=%.3f, image=%sx%s, lines=%s", angle, width, height, len(lines))
    return lines


class FullScreenOCRWorker(QtCore.QThread):
    """OCR worker that returns text lines with bounding box positions."""

    # Must stay `object` (PyQt_PyObject).  `pyqtSignal(list)` compiles to
    # `result_ready(QVariantList)`, which refuses to connect to the
    # `@pyqtSlot(object)` receiver and would also flatten the (x, y, w, h, text)
    # tuples through QVariant.
    result_ready = QtCore.pyqtSignal(object)  # list of (x, y, w, h, text)

    def __init__(self, bitmap, language_code="ru", parent=None, *, engine="windows", cancel_check=None,
                 interface_language=None):
        super().__init__(parent)
        self.bitmap = bitmap
        self.language_code = language_code
        self.engine = engine
        self._cancel_check = cancel_check
        self._interface_language = interface_language
        self.cancel_requested = False
        self.retry_after = 0

    def requestInterruption(self):
        # Keep a close or language change that arrived before QThread.start().
        self.cancel_requested = True
        super().requestInterruption()

    def _is_cancelled(self):
        return (self.cancel_requested or self.isInterruptionRequested()
                or bool(self._cancel_check and self._cancel_check()))

    def run(self):
        lines_data = []
        try:
            if self._is_cancelled():
                return
            if isinstance(self.bitmap, QtGui.QImage):
                self.bitmap = _position_ocr_bitmap(self.bitmap, self.engine)
                if self._is_cancelled():
                    return
                if self.bitmap is None:
                    language = get_cached_ocr_config().get('interface_language', 'en')
                    self.error_message = ocr_ui_text(language, 'ocr_init_failed')
                    self.result_ready.emit([])
                    return
            if self.engine != "windows":
                from api_providers import VISION_ENGINES, ProviderError, display_error
                api_engine = {name.lower(): key for name, key in VISION_ENGINES.items()}.get(self.engine)
                if api_engine:
                    config = getattr(self, 'request_config', None)
                    if config is None:
                        config = get_cached_ocr_config()
                    from api_ocr import recognize_frame, retry_delay
                    from translater import TranslationCancelledError
                    try:
                        lines_data = recognize_frame(self, api_engine, self.bitmap, self.language_code,
                            getattr(self, 'translation_target_code', None), config, self._is_cancelled, regions=True)
                    except TranslationCancelledError:
                        return
                    except ProviderError as error:
                        self.retry_after = retry_delay(error)
                        self.error_message = display_error(error, config.get('interface_language', 'en'))
                else:
                    lines_data = _recognize_image_layout(self.bitmap, self.engine, self.language_code,
                                                        cancel_check=self._is_cancelled)
                if not self._is_cancelled():
                    self.result_ready.emit(lines_data)
                return
            if not _WINRT_AVAILABLE:
                logging.error("FullScreenOCR: WinRT not available")
                self.result_ready.emit([])
                return

            lang_tag = windows_ocr_tag(self.language_code)
            logging.info(f"FullScreenOCR: using lang_tag={lang_tag}")
            engine = _get_windows_ocr_engine(lang_tag)
            if engine is None:
                logging.error("FullScreenOCR: engine is None")
                self.result_ready.emit([])
                return

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                recognized = loop.run_until_complete(run_ocr_with_engine(self.bitmap, engine))
            finally:
                loop.close()

            if self._is_cancelled():
                return

            logging.info("FullScreenOCR: result_present=%s", recognized is not None)
            if recognized:
                lines_data = _windows_ocr_lines_in_image(
                    recognized, self.bitmap.pixel_width, self.bitmap.pixel_height)
            logging.info(f"FullScreenOCR: found {len(lines_data)} text blocks")
        except _MissingTesseractLanguage as error:
            locale = self._interface_language or get_cached_ocr_config().get('interface_language', 'en')
            language = _tesseract_language_display_name(error.tess_code, locale)
            self.error_message = (ocr_ui_text(locale, 'tess_language_missing', language=language) + '\n\n' +
                                  ocr_ui_text(locale, 'install_languages_first'))
            logging.warning('%s', error)
        except Exception as e:
            self.error_message = str(e)
            _log_ocr_exception("FullScreenOCRWorker error", e)

        if not self._is_cancelled():
            self.result_ready.emit(lines_data)


def _position_ocr_bitmap(qimage, engine):
    """Convert owned QImage pixels on the OCR thread, never in the GUI."""
    from PIL import Image
    if engine == "windows":
        bitmap = qimage_to_softwarebitmap(qimage)
        if bitmap is None:
            return None
    else:
        qimage = qimage.convertToFormat(QtGui.QImage.Format_RGBA8888)
        buffer = qimage.bits()
        buffer.setsize(qimage.byteCount())
        bitmap = Image.frombytes("RGBA", (qimage.width(), qimage.height()), bytes(buffer),
                                 "raw", "RGBA", qimage.bytesPerLine()).convert("RGB")
    return bitmap


def create_position_ocr_worker(qimage, language_code, engine, *, cancel_check=None, interface_language=None):
    """Share immutable pixels cheaply; defer full-frame copies/conversions."""
    engine = usable_ocr_engine(engine).lower()
    return FullScreenOCRWorker(QtGui.QImage(qimage), language_code, engine=engine, cancel_check=cancel_check,
                               interface_language=interface_language)


_SCREEN_TEXT_PADDING = 2.0


def _layout_screen_translation_blocks(blocks, viewport_height, layout_block):
    """Check only nearby rows when expanding a translated label horizontally."""
    band_height = 32
    rows = {}
    rectangles = []

    def row_numbers(rect, padding=0.0):
        top, bottom = rect.top() - padding, rect.bottom() + padding
        if rect.isEmpty() or not math.isfinite(top) or not math.isfinite(bottom):
            return ()
        top = max(0.0, top)
        bottom = min(float(viewport_height), bottom)
        if top > bottom:
            return ()
        return range(int(top) // band_height, int(bottom) // band_height + 1)

    def add(rect):
        index = len(rectangles)
        rect = QtCore.QRectF(rect).normalized()
        rectangles.append(rect)
        for row in row_numbers(rect):
            rows.setdefault(row, []).append(index)

    for rect, _source, _translated in blocks:
        add(rect)
    painted = []
    for index, (rect, source, translated) in enumerate(blocks):
        neighbours = set()
        for row in row_numbers(rect, _SCREEN_TEXT_PADDING):
            neighbours.update(rows.get(row, ()))
        neighbours.discard(index)
        layout = layout_block(rect, source, translated, obstacles=[rectangles[i] for i in neighbours])
        add(layout[0])
        painted.append((rect, source, translated, layout))
    return painted


class FullScreenTranslateOverlay(QWidget):
    """Overlay that translates all visible text on screen and shows translations at original positions."""

    _translation_result_ready = QtCore.pyqtSignal(int, object, str)

    def __init__(self, cancelled=None):
        super().__init__()
        self.setWindowIcon(QtGui.QIcon(resource_path("icons/icon.ico")))
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint)
        self.setCursor(QtCore.Qt.ArrowCursor)

        self.translated_blocks = []  # list of (QRectF, original, translated)
        self._layout_cache = None
        self.loading = False
        self.error_message = None
        self._lines_data = []
        self.ocr_worker = None
        self._ocr_workers = set()
        self._closed = False
        self._pending_translation_pair = None
        self._translation_run_id = 0
        self._is_dragging = False
        self._drag_offset = QtCore.QPoint()
        self._translation_result_ready.connect(self._apply_translation_result)
        self._rerun_timer = QtCore.QTimer(self)
        self._rerun_timer.setSingleShot(True)
        self._rerun_timer.setInterval(180)
        self._rerun_timer.timeout.connect(self._start_pending_fullscreen_ocr)

        # Read config
        config = get_cached_ocr_config()
        saved_src = _normalize_app_language_code(
            config.get("fullscreen_translate_from") or config.get("ocr_translate_source_language"),
            "en",
        )
        saved_tgt = default_target_for_source(
            saved_src,
            config.get("fullscreen_translate_to") or config.get("ocr_translate_target_language"),
        )

        # Capture screenshot from the screen where cursor is
        cursor_pos = QtGui.QCursor.pos()
        target_screen = QApplication.screenAt(cursor_pos) or QApplication.primaryScreen()
        display_state = _capture_display_state(target_screen)
        if display_state is None:
            raise _CaptureRequestDeclined("No active screen is available")
        geo = display_state[0]

        self.screenshot = grab_screen_pixmap(target_screen, 0, 0, geo.width(), geo.height(), capture_mode="fullscreen")
        if cancelled is not None and cancelled():
            raise _CaptureRequestDeclined("The fullscreen request was cancelled")
        if _capture_display_state(target_screen) != display_state:
            raise _CaptureRequestDeclined("The selected display changed during capture")
        self._target_screen = target_screen
        _watch_capture_display(self, target_screen, display_state)
        QApplication.instance().screenRemoved.connect(self._screen_removed)
        self._ocr_scale_x = (self.screenshot.width() / geo.width()) if geo.width() and not self.screenshot.isNull() else 1.0
        self._ocr_scale_y = (self.screenshot.height() / geo.height()) if geo.height() and not self.screenshot.isNull() else 1.0
        self.setGeometry(geo)

        # Full-screen OCR needs an installed Windows OCR language, while the
        # translation target depends on the selected translator. Keep these as
        # two independent controls so any valid direction can be chosen.
        self.lang_combo = DropDownCombo(self)
        self.target_lang_combo = DropDownCombo(self)
        self.translate_arrow_label = LanguageSwapButton(self)
        self.translate_arrow_label.setCursor(QtCore.Qt.ArrowCursor)
        self.translate_arrow_label.setToolTip(
            ocr_ui_text(config.get("interface_language", "en"), "swap_languages")
        )
        self.translate_arrow_label.setAccessibleName(self.translate_arrow_label.toolTip())
        for control, key in ((self.lang_combo, "source_language"), (self.target_lang_combo, "target_language")):
            control.setToolTip(ocr_ui_text(config.get("interface_language", "en"), key))
            control.setAccessibleName(control.toolTip())
        installed = installed_ocr_language_codes(config=config)
        available_sources, pair = _capture_translation_choice(config, installed, saved_src, saved_tgt)
        self._temporary_pair = pair if pair != (saved_src, saved_tgt) else None
        for language in APP_LANGUAGES:
            if language.code not in available_sources:
                continue
            self.lang_combo.addItem(
                _cached_qt_icon(language_icon_path(language.code)),
                language.short_label,
                language.code,
            )
        no_source_languages = self.lang_combo.count() == 0
        if no_source_languages:
            missing_key = "no_installed_translation_pairs" if installed else "no_installed_languages"
            self.lang_combo.addItem(
                ocr_ui_text(config.get("interface_language", "en"), missing_key),
                None,
            )
            self.lang_combo.set_unavailable_reason(self.lang_combo.currentText())
        # Восстанавливаем последний выбор
        default_idx = self.lang_combo.findData(pair[0])
        if default_idx < 0:
            default_idx = 0
        self.lang_combo.setCurrentIndex(default_idx)

        self.translate_arrow_label.setStyleSheet(button_qss(True, selector="QToolButton", icon=True))
        self.translate_arrow_label.setFixedSize(36, 44)
        self._populate_fullscreen_target_combo(pair[1])

        self.lang_combo.currentIndexChanged.connect(self._on_fullscreen_source_changed)
        self.target_lang_combo.currentIndexChanged.connect(self._on_fullscreen_target_changed)
        self.translate_arrow_label.clicked.connect(self._swap_fullscreen_languages)
        controls_enabled = not no_source_languages and self.target_lang_combo.currentData() is not None
        self.lang_combo.setEnabled(not no_source_languages)
        self.target_lang_combo.setEnabled(controls_enabled)

        style_capture_controls(self, config, (self.lang_combo, self.translate_arrow_label, self.target_lang_combo))

        # Позиционируем элементы по центру сверху
        total_w = (
            self.lang_combo.width() + 8 + self.translate_arrow_label.width() + 8
            + self.target_lang_combo.width()
        )
        start_x = (geo.width() - total_w) // 2
        top_y = 30
        self.lang_combo.move(start_x, top_y)
        next_x = start_x + self.lang_combo.width() + 8
        self.translate_arrow_label.move(next_x, top_y)
        next_x += self.translate_arrow_label.width() + 8
        self.target_lang_combo.move(next_x, top_y)

        logging.info(f"FullScreenOverlay: screen geo={geo}, screenshot size={self.screenshot.width()}x{self.screenshot.height()}")

        if self._closed or (cancelled is not None and cancelled()):
            raise _CaptureRequestDeclined("The fullscreen request was cancelled")
        self.show()
        self.raise_()
        self.activateWindow()
        if controls_enabled:
            QtCore.QTimer.singleShot(0, self._restart_translation_from_controls)

    def _populate_fullscreen_target_combo(self, selected_target=None):
        source_code = self.lang_combo.currentData()
        self.target_lang_combo.setProperty('previousSource', source_code)
        target_code = default_target_for_source(source_code, selected_target)
        self.target_lang_combo.blockSignals(True)
        try:
            self.target_lang_combo.clear()
            available_targets = _translation_targets_for_source(source_code, get_cached_ocr_config()) if source_code else []
            for language in APP_LANGUAGES:
                if language.code not in available_targets:
                    continue
                self.target_lang_combo.addItem(
                    _cached_qt_icon(language_icon_path(language.code)),
                    language.short_label,
                    language.code,
                )
            if self.target_lang_combo.count() == 0:
                interface_language = get_cached_ocr_config().get("interface_language", "en")
                self.target_lang_combo.addItem(
                    ocr_ui_text(interface_language, "no_installed_translation_pairs"),
                    None,
                )
                self.target_lang_combo.set_unavailable_reason(self.target_lang_combo.currentText())
            else:
                idx = self.target_lang_combo.findData(target_code)
                self.target_lang_combo.setCurrentIndex(idx if idx >= 0 else 0)
                self.target_lang_combo.set_unavailable_reason()
        finally:
            self.target_lang_combo.blockSignals(False)
        self._update_fullscreen_swap_enabled()

    def _on_fullscreen_source_changed(self):
        previous_target = self.target_lang_combo.currentData()
        if previous_target == self.lang_combo.currentData():
            previous_target = self.target_lang_combo.property('previousSource')
        self._populate_fullscreen_target_combo(previous_target)
        self._on_fullscreen_target_changed()

    def _on_fullscreen_target_changed(self):
        self._temporary_pair = None
        self._update_fullscreen_swap_enabled()
        self._restart_translation_from_controls(debounce=True)

    def _update_fullscreen_swap_enabled(self):
        source = self.lang_combo.currentData()
        target = self.target_lang_combo.currentData()
        reverse_targets = (
            _translation_targets_for_source(str(target), get_cached_ocr_config())
            if target else []
        )
        self.translate_arrow_label.setEnabled(
            bool(
                source
                and target
                and self.lang_combo.findData(target) >= 0
                and str(source) in reverse_targets
            )
        )

    def _swap_fullscreen_languages(self):
        source = self.lang_combo.currentData()
        target = self.target_lang_combo.currentData()
        if not source or not target or self.lang_combo.findData(target) < 0:
            self._update_fullscreen_swap_enabled()
            return
        if str(source) not in _translation_targets_for_source(str(target), get_cached_ocr_config()):
            self._update_fullscreen_swap_enabled()
            return
        self.lang_combo.blockSignals(True)
        try:
            self.lang_combo.setCurrentIndex(self.lang_combo.findData(target))
        finally:
            self.lang_combo.blockSignals(False)
        self._populate_fullscreen_target_combo(str(source))
        target_index = self.target_lang_combo.findData(source)
        if target_index >= 0:
            self.target_lang_combo.setCurrentIndex(target_index)
        self._on_fullscreen_target_changed()

    def _persist_fullscreen_pair(self):
        source_code = self.lang_combo.currentData()
        target_code = self.target_lang_combo.currentData()
        valid = source_code in APP_LANGUAGE_CODES and target_code in APP_LANGUAGE_CODES and source_code != target_code
        # Starting a capture with a temporarily missing package is not an edit.
        if valid and (source_code, target_code) != self._temporary_pair:
            _write_ocr_config_updates({
                "fullscreen_translate_from": source_code,
                "fullscreen_translate_to": target_code,
            })
        return bool(valid)

    def _restart_translation_from_controls(self, *, debounce=False):
        if self._closed:
            return
        # Detach the old result immediately. Only starting the new OCR is
        # debounced while the user moves through several language choices.
        self._translation_run_id += 1
        self._pending_translation_pair = None
        self.translated_blocks.clear()
        self._layout_cache = None
        for worker in list(self._ocr_workers):
            try:
                worker.requestInterruption()
            except RuntimeError:
                pass
        if not self._persist_fullscreen_pair():
            self._rerun_timer.stop()
            key = 'no_installed_languages' if self.lang_combo.currentData() is None else 'no_installed_translation_pairs'
            self._fail_translation(self._translation_run_id, key)
            return
        self.src_lang = _combo_data_to_ocr_language(self.lang_combo.currentData(), "en")
        self.tgt_lang = _normalize_app_language_code(
            self.target_lang_combo.currentData(),
            default_target_for_source(self.src_lang),
        )
        self.ocr_language = self.src_lang
        self.loading = True
        self.error_message = None
        self.update()

        # Windows OCR cannot reliably process the same full-screen bitmap from
        # several language workers at once. Keep only the newest requested pair
        # and let the currently running native call finish; its result is already
        # invalidated by translation_run_id and will be ignored.
        self._pending_translation_pair = (self.src_lang, self.tgt_lang)
        if debounce:
            self._rerun_timer.start()
        else:
            self._start_pending_fullscreen_ocr()

    def _start_pending_fullscreen_ocr(self):
        if self._closed or self._ocr_workers or not self._pending_translation_pair or self._rerun_timer.isActive():
            return
        source_code, target_code = self._pending_translation_pair
        self._pending_translation_pair = None
        run_id = self._translation_run_id
        logging.info(f"FullScreenOverlay: starting OCR ({source_code}->{target_code})")
        try:
            self._start_ocr(run_id, source_code, target_code)
        except Exception:
            # Anything that stops the OCR worker from starting must surface as a
            # visible error.  Qt swallows slot exceptions through the app-wide
            # guard, which previously left the overlay showing "Translating
            # screen..." forever.
            logging.exception("FullScreenOverlay: could not start screen OCR")
            self._fail_translation(run_id, "ocr_init_failed")

    def _fail_translation(self, run_id, message_key):
        """Leave the overlay in a readable failed state instead of loading forever."""
        if run_id != self._translation_run_id:
            return
        notify_current_activity('error', f'fullscreen:{id(self)}')
        self.loading = False
        lang = get_cached_ocr_config().get("interface_language", "en")
        self.error_message = ocr_ui_text(lang, message_key)
        self.update()

    def _start_ocr(self, run_id, source_code, target_code):
        notify_current_activity('busy', f'fullscreen:{id(self)}')
        qimage = self.screenshot.toImage()
        # Bind the screenshot, recognition and any separate text translation
        # to one connection even if the user edits its server during capture.
        config = self._capture_config = deepcopy(get_cached_ocr_config())
        self._capture_translator = config.get("translator_engine", "Google")
        worker = create_position_ocr_worker(qimage, source_code, config.get("ocr_engine"))
        if worker is None:
            self._fail_translation(run_id, "ocr_init_failed")
            return
        worker.request_config = config
        worker.translation_run_id = run_id
        worker.translation_source_code = source_code
        worker.translation_target_code = target_code
        self.ocr_worker = worker
        self._ocr_workers.add(worker)
        try:
            worker.result_ready.connect(self._on_fullscreen_ocr_result)
            worker.finished.connect(self._release_finished_ocr_worker)
            _launch_capture_worker(worker)
        except Exception:
            self._ocr_workers.discard(worker)
            self.ocr_worker = None
            raise

    @QtCore.pyqtSlot(object)
    def _on_fullscreen_ocr_result(self, lines):
        worker = self.sender() or self.ocr_worker
        if worker is None:
            return
        if getattr(worker, 'error_message', ''):
            self._translation_result_ready.emit(int(getattr(worker, 'translation_run_id', -1)), [], worker.error_message)
            return
        self._on_ocr_complete(
            lines,
            int(getattr(worker, "translation_run_id", -1)),
            str(getattr(worker, "translation_source_code", "")),
            str(getattr(worker, "translation_target_code", "")),
        )

    @QtCore.pyqtSlot()
    def _release_finished_ocr_worker(self):
        worker = self.sender()
        if worker is None:
            return
        self._ocr_workers.discard(worker)
        if worker is self.ocr_worker:
            self.ocr_worker = None
        if not self._ocr_workers and self._pending_translation_pair and self.isVisible():
            QtCore.QTimer.singleShot(0, self._start_pending_fullscreen_ocr)

    def _on_ocr_complete(self, lines_data, run_id, source_code, target_code):
        if run_id != self._translation_run_id:
            return
        if not lines_data:
            self._fail_translation(run_id, "screen_no_text")
            return

        try:
            config = getattr(self, '_capture_config', None)
            if getattr(lines_data, 'translations', None) is not None:
                self._lines_data = lines_data
            else:
                settings = config if config is not None else get_cached_ocr_config()
                self._lines_data = _group_screen_ocr_lines(
                    lines_data, join_paragraphs=settings.get('ocr_join_paragraphs', True) is True)
            if not self._lines_data:
                self._fail_translation(run_id, "screen_no_text")
                return
            import threading
            import copy
            threading.Thread(
                target=self._translate_all,
                args=(run_id, copy.copy(self._lines_data), source_code, target_code,
                      getattr(self, '_capture_translator', None), config),
                daemon=True,
            ).start()
        except Exception:
            logging.exception("FullScreenOverlay: could not start screen translation")
            self._fail_translation(run_id, "translation_failed")

    def _translate_all(self, run_id, lines_data, source_code, target_code, engine=None, request_config=None):
        if run_id != self._translation_run_id:
            return
        blocks = []
        error_message = ""
        try:
            src, tgt = source_code, target_code
            logging.info(f"FullScreenOverlay: translating {len(lines_data)} blocks ({src}->{tgt})")

            translated_texts = getattr(lines_data, 'translations', None)
            if translated_texts is None:
                engine = engine or get_cached_ocr_config().get("translator_engine", "Google")
                translated_texts = _translate_screen_with_engine(
                    [item[4] for item in lines_data], src, tgt, engine,
                    lambda: run_id != self._translation_run_id, request_config=request_config)

            if translated_texts and any(translated_texts):
                for i, (x, y, w, h, orig) in enumerate(lines_data):
                    tr = translated_texts[i].strip() if i < len(translated_texts) else orig
                    if not tr:
                        tr = orig
                    blocks.append(
                        (
                            QtCore.QRectF(
                                x / self._ocr_scale_x,
                                y / self._ocr_scale_y,
                                w / self._ocr_scale_x,
                                h / self._ocr_scale_y,
                            ),
                            orig,
                            tr,
                        )
                    )
            else:
                config = get_cached_ocr_config()
                lang = config.get("interface_language", "en")
                error_message = ocr_ui_text(lang, "translation_failed")
        except Exception as e:
            error_message = str(e)

        if run_id == self._translation_run_id:
            try:
                self._translation_result_ready.emit(run_id, blocks, error_message)
            except RuntimeError:
                # Closing the overlay can delete the Qt receiver between the check and emit.
                pass

    @QtCore.pyqtSlot(int, object, str)
    def _apply_translation_result(self, run_id, blocks, error_message):
        if run_id != self._translation_run_id:
            return
        self.translated_blocks = list(blocks or [])
        self._layout_cache = None
        self.error_message = str(error_message or "") or None
        self.loading = False
        notify_current_activity('error' if self.error_message or not self.translated_blocks else 'success',
                                f'fullscreen:{id(self)}')
        if self.translated_blocks and not self.error_message:
            original_text = "\n".join(str(block[1] or "") for block in self.translated_blocks)
            translated_text = "\n".join(str(block[2] or "") for block in self.translated_blocks)
            save_translation_history(original_text, translated_text, self.tgt_lang)
        self.update()

    # ---- painting --------------------------------------------------

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing)

        # Screenshot as background
        # OCR boxes use the actual pixel-to-viewport ratios. Some capture
        # backends return physical pixels with a nominal DPR of one.
        painter.drawPixmap(self.rect(), self.screenshot)
        # Keep the original screen intact after translation.  Dimming is only
        # useful while choosing a direction or waiting for OCR; replacement
        # mode should look like the source words themselves were changed.
        if self.loading or self.error_message or not self.translated_blocks:
            painter.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 72))

        if self.loading:
            self._paint_loading(painter)
        elif self.error_message:
            self._paint_center_msg(painter, self.error_message, QtGui.QColor(80, 20, 20, 230))
        elif self.translated_blocks:
            metrics = (self.width(), self.height(), self.logicalDpiX(), self.logicalDpiY(),
                       self.devicePixelRatioF(), self.font().key())
            if self._layout_cache is None or self._layout_cache[0] != metrics:
                self._layout_cache = metrics, _layout_screen_translation_blocks(
                    self.translated_blocks, self.height(), self._translation_block_layout)
            painted_blocks = self._layout_cache[1]

            # Paint every replacement background first.  Text is painted in a
            # second pass so an adjacent background can never erase glyphs that
            # were already drawn during the same frame.
            for rect_f, original, translated, layout in painted_blocks:
                self._paint_block(
                    painter,
                    rect_f,
                    original,
                    translated,
                    layout=layout,
                    draw_text=False,
                )
            for rect_f, original, translated, layout in painted_blocks:
                self._paint_block(
                    painter,
                    rect_f,
                    original,
                    translated,
                    layout=layout,
                    draw_background=False,
                )
            self._paint_hint(painter, painted_blocks)
        # else: начальный экран — комбо-бокс и кнопка видны поверх скриншота

        painter.end()

    def _paint_loading(self, painter):
        config = get_cached_ocr_config()
        lang = config.get("interface_language", "en")
        text = ocr_ui_text(lang, "translating_screen")
        self._paint_center_msg(painter, text, QtGui.QColor(30, 20, 60, 230))

    def _paint_center_msg(self, painter, text, bg_color):
        cx, cy = self.width() // 2, self.height() // 2
        font = QtGui.QFont("Segoe UI", 15, QtGui.QFont.Bold)
        painter.setFont(font)
        fm = QtGui.QFontMetrics(font)
        tw = fm.horizontalAdvance(text) + 40
        box = QtCore.QRectF(cx - tw / 2, cy - 25, tw, 50)
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(bg_color)
        painter.drawRoundedRect(box, 12, 12)
        painter.setPen(QtGui.QColor(220, 200, 255))
        painter.drawText(box, QtCore.Qt.AlignCenter, text)

    def _translation_block_layout(
        self,
        rect_f,
        original,
        text,
        occupied=None,
        obstacles=None,
    ):
        # Each Windows OCR result is a visual line.  Keep its translation on one
        # line as well: wrapping a long translation inside a tiny source height
        # created tall side cards and overlapping fragments.  The replacement
        # may grow horizontally, but only through space where no other OCR line
        # or translated block exists.
        from text_direction import directional_text_flags, single_line_text
        text = single_line_text(text)
        pad = _SCREEN_TEXT_PADDING
        screen_margin = 8.0
        bounds = QtCore.QRectF(
            screen_margin,
            screen_margin,
            max(1.0, self.width() - screen_margin * 2),
            max(1.0, self.height() - screen_margin * 2),
        )
        source_rect = QtCore.QRectF(rect_f).normalized()
        empty_layout = (QtCore.QRectF(), QtCore.QRectF(), QtGui.QFont("Segoe UI", 6),
                        QtCore.Qt.AlignLeft | QtCore.Qt.TextSingleLine)
        if (rect_f.width() <= 0 or rect_f.height() <= 0
                or not all(math.isfinite(value) for value in (rect_f.x(), rect_f.y(), rect_f.width(), rect_f.height()))):
            return empty_layout
        source_rect = source_rect.intersected(bounds)
        if source_rect.isEmpty():
            # Invalid/off-screen OCR coordinates must never pile up at (8, 8).
            # Keep every replacement anchored to an actual visible source row.
            return empty_layout

        # Decide which side a neighbour is on before adding background
        # padding. A touching column can be inside the padding and still
        # fully outside the actual OCR line.
        source_left, source_right = source_rect.left(), source_rect.right()
        source_rect = source_rect.adjusted(-pad, -pad, pad, pad).intersected(bounds)
        left_limit = bounds.left()
        right_limit = bounds.right()
        blocker_gap = 3.0
        for blocker in chain(obstacles or (), occupied or ()):
            blocker = QtCore.QRectF(blocker).normalized().intersected(bounds)
            if blocker.isEmpty():
                continue
            vertical_overlap = max(
                0.0,
                min(source_rect.bottom(), blocker.bottom())
                - max(source_rect.top(), blocker.top()),
            )
            minimum_overlap = max(
                2.0,
                min(source_rect.height(), blocker.height()) * 0.35,
            )
            if vertical_overlap < minimum_overlap:
                continue
            if blocker.right() <= source_left:
                left_limit = max(left_limit, min(source_left, blocker.right() + blocker_gap))
            elif blocker.left() >= source_right:
                right_limit = min(right_limit, max(source_right, blocker.left() - blocker_gap))
            else:
                # Split small OCR edge jitter symmetrically. A box which
                # spans the line is not a neighbouring column.
                # Fractional display scaling can leave a subpixel rounding
                # remainder even at exactly two logical pixels.
                tolerance = min(pad, (source_right - source_left) / 4, blocker.width() / 4) + 1e-6
                if blocker.right() - source_left <= tolerance:
                    left_limit = max(left_limit, (source_left + blocker.right()) / 2)
                elif source_right - blocker.left() <= tolerance:
                    right_limit = min(right_limit, (source_right + blocker.left()) / 2)

        source_rect.setLeft(max(source_rect.left(), left_limit))
        source_rect.setRight(min(source_rect.right(), right_limit))
        corridor_width = max(source_rect.width(), right_limit - left_limit)
        # Do not let one tiny OCR fragment turn into a card spanning half the
        # screen.  A modest local expansion plus font fitting is less invasive
        # and preserves nearby imagery that OCR did not recognize as text.
        local_width_cap = max(
            source_rect.width() * 2.2,
            source_rect.width() + 160.0,
        )
        available_width = max(
            source_rect.width(),
            min(corridor_width, local_width_cap),
        )
        source_line_height = max(8.0, rect_f.height())
        start_font_size = max(7, min(30, int(source_line_height * 0.72)))
        # A short replacement for a centered menu label must keep its center.
        # Full-width paragraphs retain their normal language-specific alignment.
        centered = rect_f.width() < self.width() * 0.75 and abs(rect_f.center().x() - self.width() / 2) <= 2
        horizontal = QtCore.Qt.AlignHCenter if centered else directional_text_flags(text)
        flags = horizontal | QtCore.Qt.AlignVCenter | QtCore.Qt.TextSingleLine

        # A long response can take more time to shape at every candidate
        # size than the rest of the overlay. When space is under two pixels
        # per character, check whether even 6 pt at 50% stretch is too wide.
        # Length alone cannot decide this: marks may have zero advance.
        smallest_width = None
        if len(text) * 2 > available_width:
            smallest_width = QtGui.QFontMetrics(QtGui.QFont("Segoe UI", 6)).horizontalAdvance(text)
            if smallest_width > available_width * 2:
                start_font_size = 6
        for font_size in range(start_font_size, 5, -1):
            font = QtGui.QFont("Segoe UI", font_size)
            metrics = QtGui.QFontMetrics(font)
            if font_size > 6 and metrics.height() + 1 > source_rect.height():
                continue
            chosen_font = font
            text_width = (smallest_width if font_size == 6 and smallest_width is not None
                          else metrics.horizontalAdvance(text))
            required_width = text_width + pad * 2
            if required_width <= available_width:
                break

        required_width = min(available_width, max(source_rect.width(), required_width))
        desired_left = source_rect.center().x() - required_width / 2.0
        desired_left = max(left_limit, min(desired_left, right_limit - required_width))
        bg_rect = QtCore.QRectF(
            desired_left,
            source_rect.top(),
            required_width,
            source_rect.height(),
        ).intersected(bounds)

        # Extremely long unbroken strings can still exceed the whole free
        # corridor at 6 pt.  Condense only as a last resort, keeping the full
        # translation visible instead of clipping or replacing it with an
        # ellipsis.
        pad = min(pad, max(0.0, (bg_rect.width() - 1) / 2))
        available_text_width = max(1.0, bg_rect.width() - pad * 2)
        if text_width > available_text_width:
            stretch = max(50, min(100, int(100 * available_text_width / text_width)))
            chosen_font.setStretch(stretch)

        draw_rect = bg_rect.adjusted(pad, 0.0, -pad, 0.0)
        return bg_rect, draw_rect, chosen_font, flags

    def _paint_block(
        self,
        painter,
        rect_f,
        original,
        text,
        layout=None,
        draw_background=True,
        draw_text=True,
    ):
        bg_rect, draw_rect, font, flags = layout or self._translation_block_layout(
            rect_f, original, text
        )
        if bg_rect.isEmpty():
            return
        background, foreground = self._replacement_palette(
            QtCore.QRectF(rect_f).normalized().adjusted(-2, -2, 2, 2)
        )
        if draw_background:
            painter.setPen(QtCore.Qt.NoPen)
            painter.setBrush(background)
            painter.drawRect(bg_rect)
        if draw_text:
            from text_direction import text_option, single_line_text
            text = single_line_text(text)
            option = text_option(text, QtCore.Qt.AlignCenter if flags & QtCore.Qt.AlignHCenter else None)
            painter.setFont(font)
            painter.setPen(foreground)
            measured_width = painter.fontMetrics().horizontalAdvance(str(text or ""))
            if measured_width > draw_rect.width() and measured_width > 0:
                # QFont stretch has platform-specific rounding.  A final
                # painter transform guarantees that the last glyph remains
                # visible instead of being clipped at the rectangle edge.
                horizontal_scale = max(0.05, draw_rect.width() / measured_width)
                painter.save()
                painter.setClipRect(bg_rect)
                painter.translate(draw_rect.left(), 0)
                painter.scale(horizontal_scale, 1.0)
                scaled_rect = QtCore.QRectF(
                    0,
                    draw_rect.top(),
                    draw_rect.width() / horizontal_scale,
                    draw_rect.height(),
                )
                painter.drawText(scaled_rect, text, option)
                painter.restore()
            else:
                painter.drawText(draw_rect, text, option)

    def _replacement_palette(self, rect_f):
        """Estimate the source area's background and readable foreground.

        Sampling the perimeter avoids most glyph pixels and gives a simple
        local inpainting effect for white documents, dark game UI, and colored
        menu bars without introducing detached purple cards.
        """
        frame_key = (self.screenshot.cacheKey(), self.width(), self.height(),
                     self.screenshot.devicePixelRatioF())
        if getattr(self, '_palette_frame_key', None) != frame_key:
            self._palette_frame_key = frame_key
            self._palette_image = self.screenshot.toImage()
            self._palette_cache = {}
        key = rect_f.getRect()
        cached = self._palette_cache.get(key)
        if cached is not None:
            return QtGui.QColor(cached[0]), QtGui.QColor(cached[1])
        image = self._palette_image
        if image.isNull():
            return QtGui.QColor(17, 15, 31, 252), QtGui.QColor(247, 243, 255)
        scale_x = image.width() / max(1, self.width())
        scale_y = image.height() / max(1, self.height())
        left = max(0.0, rect_f.left())
        right = min(float(self.width() - 1), rect_f.right())
        top = max(0.0, rect_f.top())
        bottom = min(float(self.height() - 1), rect_f.bottom())
        samples = []

        def add_sample(x, y):
            px = max(0, min(image.width() - 1, int(round(x * scale_x))))
            py = max(0, min(image.height() - 1, int(round(y * scale_y))))
            color = image.pixelColor(px, py)
            samples.append((color.red(), color.green(), color.blue()))

        for step in range(13):
            fraction = step / 12.0
            x = left + (right - left) * fraction
            y = top + (bottom - top) * fraction
            add_sample(x, top)
            add_sample(x, bottom)
            add_sample(left, y)
            add_sample(right, y)
        if not samples:
            return QtGui.QColor(17, 15, 31, 252), QtGui.QColor(247, 243, 255)

        def median(channel):
            values = sorted(sample[channel] for sample in samples)
            return values[len(values) // 2]

        red, green, blue = median(0), median(1), median(2)
        background = QtGui.QColor(red, green, blue)
        luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
        foreground = (
            QtGui.QColor(22, 22, 25)
            if luminance >= 145
            else QtGui.QColor(250, 248, 253)
        )
        if len(self._palette_cache) >= 2048:
            self._palette_cache.clear()
        self._palette_cache[key] = (QtGui.QColor(background), QtGui.QColor(foreground))
        return background, foreground

    def _paint_hint(self, painter, painted_blocks):
        lang = get_cached_ocr_config().get("interface_language", "en")
        painter.setFont(QtGui.QFont("Segoe UI", 11))
        fm = painter.fontMetrics()
        height = max(28, fm.height() + 8)
        controls = [control.geometry() for control in
                    (self.lang_combo, self.target_lang_combo, self.translate_arrow_label)
                    if not control.isHidden()]
        # A long localized hint must never cover the translation or the selectors.
        for hint in (ocr_ui_text(lang, "fullscreen_hint"), "Esc"):
            width = fm.horizontalAdvance(hint) + 24
            right, bottom = self.width() - width - 15, self.height() - height - 15
            if right < 15 or bottom < 15:
                continue
            for x, y in ((right, 15), (15, 15), (right, bottom), (15, bottom)):
                box = QtCore.QRectF(x, y, width, height)
                safe = box.adjusted(-4, -4, 4, 4)
                if any(safe.intersects(QtCore.QRectF(r)) for r in controls):
                    continue
                if any(safe.intersects(layout[0]) for _, _, _, layout in painted_blocks):
                    continue
                painter.setPen(QtCore.Qt.NoPen)
                painter.setBrush(QtGui.QColor(0, 0, 0, 195))
                painter.drawRoundedRect(box, 6, 6)
                painter.setPen(QtGui.QColor(245, 245, 245))
                painter.drawText(box, QtCore.Qt.AlignCenter, hint)
                return

    # ---- input -----------------------------------------------------

    def keyPressEvent(self, event):
        if event.key() == QtCore.Qt.Key_Escape:
            self.close()

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.RightButton:
            event.accept()
            self.close()
            return
        super().mousePressEvent(event)

    def _screen_removed(self, screen):
        if screen is self._target_screen and not self._closed:
            self.close()

    def _display_changed(self):
        if not self._closed and _capture_display_state(self._target_screen) != self._captured_display:
            self.close()

    def closeEvent(self, event):
        global _fullscreen_overlay_ref
        self._closed = True
        notify_current_activity('idle', f'fullscreen:{id(self)}', only_if_busy=True)
        self._translation_run_id += 1
        self._rerun_timer.stop()
        self._pending_translation_pair = None
        for worker in list(self._ocr_workers):
            try:
                worker.requestInterruption()
            except RuntimeError:
                pass
        self.ocr_worker = None
        self._ocr_workers.clear()
        self.screenshot = QtGui.QPixmap()
        self._palette_image = QtGui.QImage()
        self._palette_cache = {}
        self._lines_data = []
        self.translated_blocks.clear()
        self._layout_cache = None
        if _fullscreen_overlay_ref is None or _fullscreen_overlay_ref is self:
            _fullscreen_overlay_ref = None
            try:
                from mode_coordinator import release_mode
                release_mode("fullscreen")
            except Exception:
                pass
        super().closeEvent(event)
        self.deleteLater()


_fullscreen_overlay_ref = None


def run_fullscreen_translate():
    """Launch (or toggle) the fullscreen translate overlay."""
    global _fullscreen_overlay_ref
    if _queue_capture_outside_gui(run_fullscreen_translate):
        return
    from mode_coordinator import release_mode, request_mode

    stopped = False
    overlay = None
    def stop_fullscreen():
        global _fullscreen_overlay_ref
        nonlocal stopped
        stopped = True
        if _fullscreen_overlay_ref is overlay:
            _fullscreen_overlay_ref = None
        if overlay is not None:
            try:
                overlay.close()
            except RuntimeError:
                pass

    if not request_mode("fullscreen", stop_fullscreen) or stopped:
        return
    app = QApplication.instance()
    if app is None:
        release_mode("fullscreen")
        return
    try:
        if getattr(app, '_area_result_card', None) is not None:
            from area_result import close_card
            close_card()
        overlay = FullScreenTranslateOverlay(lambda: stopped)
        if stopped:
            overlay.close()
        elif not overlay._closed:
            _fullscreen_overlay_ref = overlay
    except _CaptureRequestDeclined as exc:
        if not stopped:
            release_mode("fullscreen")
        logging.info("Fullscreen capture stopped: %s", exc)
    except Exception:
        if not stopped:
            release_mode("fullscreen")
        raise


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "translate":
        run_screen_capture("translate")
    else:
        run_screen_capture()
