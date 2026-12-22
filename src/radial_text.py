"""Radial menu labels; action names and dialog buttons use the shared translations."""
_COPY = {
    'en': ('Radial menu', 'Open with right + left click', 'Hold the right mouse button and press the left. Point to an action and release, or release in the centre and click an icon. Esc closes the menu.', 'Display time (seconds)', 'Actions', 'The gesture works inside the app. For other windows, assign the command below to a system shortcut.', 'Allow Accessibility access in macOS System Settings to use the gesture in other apps.', 'The global gesture is unavailable. You can open the radial menu from the main window’s context menu.'),
    'ru': ('Радиальное меню', 'Открывать сочетанием ПКМ + ЛКМ', 'Удерживая правую кнопку мыши, нажмите левую. Наведите на действие и отпустите или отпустите в центре и нажмите на значок. Esc закрывает меню.', 'Время показа (секунды)', 'Действия', 'Жест работает внутри приложения. Для других окон назначьте сочетание клавиш для команды ниже в настройках системы.', 'Разрешите универсальный доступ в настройках macOS, чтобы жест работал в других приложениях.', 'Глобальный жест недоступен. Радиальное меню можно открыть через контекстное меню главного окна.'),
    'es': ('Menú radial', 'Abrir con los botones derecho e izquierdo', 'Mantén pulsado el botón derecho y pulsa el izquierdo. Apunta a una acción y suelta, o suelta en el centro y pulsa un icono. Esc cierra el menú.', 'Tiempo visible (segundos)', 'Acciones', 'El gesto funciona dentro de la aplicación. Para otras ventanas, asigna el comando de abajo a un atajo del sistema.', 'Permite el acceso de Accesibilidad en los ajustes de macOS para usar el gesto en otras aplicaciones.', 'El gesto global no está disponible. Abre el menú radial desde el menú contextual de la ventana principal.'),
    'de': ('Radialmenü', 'Mit rechter und linker Maustaste öffnen', 'Halte die rechte Maustaste und drücke die linke. Zeige auf eine Aktion und lasse los. Alternativ in der Mitte loslassen und auf ein Symbol klicken. Esc schließt das Menü.', 'Anzeigedauer (Sekunden)', 'Aktionen', 'Die Geste funktioniert in der App. Für andere Fenster weise dem folgenden Befehl ein Systemtastenkürzel zu.', 'Erlaube den Zugriff unter Bedienungshilfen in den macOS-Systemeinstellungen, um die Geste in anderen Apps zu nutzen.', 'Die globale Geste ist nicht verfügbar. Öffne das Radialmenü über das Kontextmenü des Hauptfensters.'),
    'fr': ('Menu radial', 'Ouvrir avec les boutons droit et gauche', 'Maintenez le bouton droit et appuyez sur le gauche. Pointez une action et relâchez, ou relâchez au centre et cliquez sur une icône. Échap ferme le menu.', 'Durée d’affichage (secondes)', 'Actions', 'Le geste fonctionne dans l’application. Pour les autres fenêtres, associez la commande ci-dessous à un raccourci système.', 'Autorisez l’accès dans les réglages Accessibilité de macOS pour utiliser le geste dans d’autres applications.', 'Le geste global est indisponible. Ouvrez le menu radial depuis le menu contextuel de la fenêtre principale.'),
    'zh': ('环形菜单', '按住右键再按左键打开', '按住鼠标右键，再按左键。指向所需操作后松开，或在中心松开后点击图标。按 Esc 关闭菜单。', '显示时间（秒）', '操作', '手势在应用内有效。如需在其他窗口使用，请为下方命令设置系统快捷键。', '请在 macOS 系统设置的“辅助功能”中允许访问，以便在其他应用中使用手势。', '全局手势不可用。可从主窗口的右键菜单打开环形菜单。'),
    'pt': ('Menu radial', 'Abrir com os botões direito e esquerdo', 'Segure o botão direito e pressione o esquerdo. Aponte para uma ação e solte, ou solte no centro e clique em um ícone. Esc fecha o menu.', 'Tempo de exibição (segundos)', 'Ações', 'O gesto funciona no aplicativo. Para outras janelas, atribua o comando abaixo a um atalho do sistema.', 'Permita o acesso em Acessibilidade nos Ajustes do macOS para usar o gesto em outros aplicativos.', 'O gesto global está indisponível. Abra o menu radial pelo menu de contexto da janela principal.'),
    'it': ('Menu radiale', 'Apri con i pulsanti destro e sinistro', 'Tieni premuto il pulsante destro e premi il sinistro. Punta un’azione e rilascia, oppure rilascia al centro e fai clic su un’icona. Esc chiude il menu.', 'Durata (secondi)', 'Azioni', 'Il gesto funziona nell’app. Per le altre finestre, assegna il comando qui sotto a una scorciatoia di sistema.', 'Consenti l’accesso in Accessibilità nelle impostazioni di macOS per usare il gesto in altre app.', 'Il gesto globale non è disponibile. Apri il menu radiale dal menu contestuale della finestra principale.'),
    'ar': ('القائمة الدائرية', 'فتح بالزرين الأيمن والأيسر', 'اضغط باستمرار على زر الفأرة الأيمن ثم اضغط على الزر الأيسر. أشر إلى إجراء وأفلت الزر، أو أفلت الزر في الوسط وانقر على أيقونة. يُغلق Esc القائمة.', 'مدة العرض (بالثواني)', 'الإجراءات', 'تعمل الإيماءة داخل التطبيق. لاستخدام القائمة في النوافذ الأخرى، عيّن اختصارًا للأمر أدناه في إعدادات النظام.', 'اسمح بالوصول ضمن تسهيلات الاستخدام في إعدادات macOS لاستخدام الإيماءة في تطبيقات أخرى.', 'الإيماءة العامة غير متاحة. يمكنك فتح القائمة الدائرية من قائمة السياق في النافذة الرئيسية.'),
    'tr': ('Dairesel menü', 'Sağ ve sol tıkla aç', 'Sağ düğmeyi basılı tutup sol düğmeye basın. Bir eyleme yönelip bırakın ya da ortada bırakıp bir simgeye tıklayın. Esc menüyü kapatır.', 'Gösterim süresi (saniye)', 'Eylemler', 'Hareket uygulama içinde çalışır. Diğer pencereler için aşağıdaki komuta bir sistem kısayolu atayın.', 'Hareketi diğer uygulamalarda kullanmak için macOS ayarlarında Erişilebilirlik izni verin.', 'Genel hareket kullanılamıyor. Dairesel menüyü ana pencerenin bağlam menüsünden açabilirsiniz.'),
    'hi': ('रेडियल मेन्यू', 'दाएँ और बाएँ क्लिक से खोलें', 'माउस का दायाँ बटन दबाए रखते हुए बायाँ बटन दबाएँ। किसी क्रिया की ओर ले जाकर छोड़ें या बीच में छोड़कर आइकन पर क्लिक करें। Esc से मेन्यू बंद होता है।', 'दिखाने का समय (सेकंड)', 'क्रियाएँ', 'यह इशारा ऐप में काम करता है। दूसरी विंडो के लिए नीचे दी गई कमांड को सिस्टम शॉर्टकट से जोड़ें।', 'दूसरे ऐप में इशारे का उपयोग करने के लिए macOS सेटिंग्स में ऐक्सेसिबिलिटी की अनुमति दें।', 'ग्लोबल इशारा उपलब्ध नहीं है। मुख्य विंडो के संदर्भ मेन्यू से रेडियल मेन्यू खोलें।'),
    'id': ('Menu radial', 'Buka dengan klik kanan dan kiri', 'Tahan tombol kanan lalu tekan tombol kiri. Arahkan ke tindakan dan lepaskan, atau lepaskan di tengah lalu klik ikon. Esc menutup menu.', 'Durasi tampilan (detik)', 'Tindakan', 'Gestur berfungsi di dalam aplikasi. Untuk jendela lain, tetapkan pintasan sistem untuk perintah di bawah ini.', 'Izinkan akses di pengaturan Aksesibilitas macOS untuk menggunakan gestur di aplikasi lain.', 'Gestur global tidak tersedia. Buka menu radial dari menu konteks jendela utama.'),
}
_KEYS = ('title', 'enabled', 'help', 'time', 'actions', 'app-only', 'mac-accessibility', 'unavailable')


_WAYLAND_SHORTCUT_HINT = {
    'en': 'When you use the shortcut from another app, Wayland chooses where the menu opens. Use the arrow keys to select an action and Enter to run it.',
    'ru': 'При вызове из другого приложения место для меню выбирает Wayland. Стрелками выберите действие и нажмите Enter.',
    'es': 'Si usas el atajo desde otra aplicación, Wayland decide dónde aparece el menú. Elige una acción con las flechas y pulsa Intro.',
    'de': 'Beim Aufruf aus einer anderen App bestimmt Wayland die Position des Menüs. Wähle eine Aktion mit den Pfeiltasten und bestätige mit der Eingabetaste.',
    'fr': 'Depuis une autre application, Wayland choisit où ouvrir le menu. Sélectionnez une action avec les flèches et appuyez sur Entrée.',
    'zh': '从其他应用使用快捷键时，菜单的位置由 Wayland 决定。使用方向键选择操作，然后按 Enter 键执行。',
    'pt': 'Ao usar o atalho em outro aplicativo, o Wayland decide onde abrir o menu. Selecione uma ação com as setas e pressione Enter.',
    'it': 'Quando usi la scorciatoia da un’altra app, Wayland decide dove aprire il menu. Scegli un’azione con le frecce e premi Invio.',
    'ar': 'عند استخدام الاختصار من تطبيق آخر، يحدد Wayland موضع القائمة. اختر الإجراء بمفاتيح الأسهم ثم اضغط على Enter.',
    'tr': 'Kısayolu başka bir uygulamadan kullandığınızda menünün yerini Wayland belirler. Ok tuşlarıyla bir eylem seçip Enter tuşuna basın.',
    'hi': 'किसी दूसरे ऐप से शॉर्टकट चलाने पर Wayland तय करता है कि मेन्यू कहाँ खुलेगा। तीर वाली कुंजियों से कोई कार्रवाई चुनें और Enter दबाएँ।',
    'id': 'Saat pintasan dipakai dari aplikasi lain, Wayland menentukan posisi menu. Pilih tindakan dengan tombol panah lalu tekan Enter.',
}


_SETUP = {
    'en': ('Open your favorite actions at the pointer with a keyboard shortcut or mouse gesture.',
           'Keyboard shortcut', 'Hold the right mouse button and click the left one', 'Right + left', 'Set up…'),
    'ru': ('Задайте клавиши или включите жест мышью для меню у курсора.',
           'Горячая клавиша', 'Открывать мышью, зажав правую кнопку и нажав левую', 'ПКМ + ЛКМ', 'Настроить…'),
    'es': ('Asigna un atajo o activa el gesto del ratón para abrir las acciones junto al cursor.',
           'Atajo de teclado', 'Mantener el botón derecho y pulsar el izquierdo', 'Der. + izq.', 'Configurar…'),
    'de': ('Öffne Aktionen am Mauszeiger mit einem Tastenkürzel oder einer Mausgeste.',
           'Tastenkürzel', 'Rechte Maustaste halten und die linke drücken', 'Rechts + links', 'Einrichten…'),
    'fr': ('Ouvrez vos actions au niveau du pointeur avec un raccourci clavier ou un geste de la souris.',
           'Raccourci clavier', 'Maintenir le clic droit et appuyer sur le bouton gauche', 'Droit + gauche', 'Configurer…'),
    'zh': ('设置快捷键或启用鼠标手势，即可在光标处打开常用操作。',
           '快捷键', '按住鼠标右键再按左键打开', '右键 + 左键', '设置…'),
    'pt': ('Use um atalho de teclado ou um gesto do mouse para abrir as ações junto ao cursor.',
           'Atalho de teclado', 'Manter o botão direito pressionado e clicar com o esquerdo', 'Dir. + esq.', 'Configurar…'),
    'it': ('Apri le azioni accanto al puntatore con una scorciatoia da tastiera o un gesto del mouse.',
           'Scorciatoia', 'Tieni premuto il tasto destro e premi il sinistro', 'Destro + sinistro', 'Configura…'),
    'ar': ('عيّن اختصار لوحة مفاتيح أو فعّل إيماءة الفأرة لعرض الإجراءات عند المؤشر.',
           'اختصار لوحة المفاتيح', 'اضغط مطولًا على زر الفأرة الأيمن ثم اضغط على الزر الأيسر', 'الأيمن ثم الأيسر', 'إعداد…'),
    'tr': ('İmleçte eylemleri açmak için bir klavye kısayolu ayarlayın veya fare hareketini etkinleştirin.',
           'Klavye kısayolu', 'Sağ fare düğmesini basılı tutup sol düğmeye bas', 'Sağ + sol', 'Ayarla…'),
    'hi': ('कर्सर के पास विकल्प खोलने के लिए कीबोर्ड शॉर्टकट सेट करें या माउस जेस्चर चालू करें।',
           'कीबोर्ड शॉर्टकट', 'माउस का दायाँ बटन दबाए रखकर बायाँ बटन दबाएँ', 'दायाँ + बायाँ', 'सेट करें…'),
    'id': ('Atur pintasan keyboard atau aktifkan gestur mouse untuk membuka tindakan di posisi kursor.',
           'Pintasan keyboard', 'Tahan tombol kanan mouse lalu tekan tombol kiri', 'Kanan + kiri', 'Atur…'),
}
_SETUP_KEYS = ('configure', 'shortcut', 'mouse', 'chord', 'setup')
_TIME_LABEL = {
    'en': 'Duration (s)', 'ru': 'Время показа, с', 'es': 'Duración (s)', 'de': 'Dauer (s)',
    'fr': 'Durée (s)', 'zh': '显示时长（秒）', 'pt': 'Duração (s)', 'it': 'Durata (s)',
    'ar': 'مدة العرض (ث)', 'tr': 'Süre (sn)', 'hi': 'अवधि (सेकंड)', 'id': 'Durasi (dtk)',
}


def wayland_shortcut_hint(language):
    return _WAYLAND_SHORTCUT_HINT.get(language, _WAYLAND_SHORTCUT_HINT['en'])


def radial_text(language, key):
    if key == 'duration':
        return _TIME_LABEL.get(language, _TIME_LABEL['en'])
    if key in _SETUP_KEYS:
        return _SETUP.get(language, _SETUP['en'])[_SETUP_KEYS.index(key)]
    return _COPY.get(language, _COPY['en'])[_KEYS.index(key)]
