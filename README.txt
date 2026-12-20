VISOR 1.7.8 · обновление №36 · разработчик PLKNX (2026)
VISOR 1.7.8 · update #36 · developed by PLKNX (2026)

РУССКИЙ
В этом архиве нет читаемого исходного кода: приложение лежит в защищённом файле visor_app.vpk (зашифровано, подписано, скомпилировано под Python 3.12).

СБОРКА УСТАНОВЩИКА (на вашем компьютере с Windows)
1) Распакуйте архив целиком и запустите build_VISOR_setup.bat (нужен интернет; Python 3.12 поставится через winget). Через 3–5 минут появится VISOR_Setup.exe.
2) Запустите VISOR_Setup.exe, выберите папку и ярлыки, нажмите «Установить».
Без Python: загрузите архив в репозиторий GitHub вместе с папкой .github, затем Actions -> Build VISOR installer -> Run workflow -> VISOR_Setup.exe в Artifacts.
Важно: сборка должна идти на Python 3.12, под эту версию скомпилирован код.
Установщик сам выбирает язык (русский или английский) по языку Windows. Приложение тоже: язык можно сменить в Настройках.
Установщик не собран в этом архиве: .exe создаётся вашей сборкой, и я не запускал его на Windows. Если сборка или установка завершатся ошибкой, пришлите текст из build.log или build_setup.log.

ПАТЧИ: Настройки -> «Обновления приложения» -> «Установить патч (.zip)». Подпись патча проверяется; чужие или изменённые патчи не устанавливаются.
Нужен Microsoft Edge WebView2 Runtime (есть в Windows 11 и в новых Windows 10).
Защита не абсолютна: опытный человек может извлечь код из любой программы на Python. Она закрывает код от просмотра и простого копирования.
Ключ HenrikDev API встроен по умолчанию; свой ключ можно ввести в Настройках. Не публикуйте ключи в открытом виде.

ENGLISH
This archive contains no readable source code: the app is stored in the protected file visor_app.vpk (encrypted, signed, compiled for Python 3.12).

BUILDING THE INSTALLER (on your Windows PC)
1) Unpack the whole archive and run build_VISOR_setup.bat (internet required; Python 3.12 is installed through winget). VISOR_Setup.exe appears in 3-5 minutes.
2) Run VISOR_Setup.exe, choose the folder and shortcuts, press Install.
Without Python: upload the archive to a GitHub repository together with the .github folder, then Actions -> Build VISOR installer -> Run workflow -> VISOR_Setup.exe in Artifacts.
The build must run on Python 3.12, because the code is compiled for that version.
The installer picks Russian or English from the Windows language. The app does too, and the language can be changed in Settings.
The .exe is not included: it is produced by your build, and it has not been run on Windows by me. If the build or install fails, send the text from build.log or build_setup.log.

PATCHES: Settings -> App updates -> Install a patch (.zip). The patch signature is verified; foreign or modified patches are rejected.
Microsoft Edge WebView2 Runtime is required (included in Windows 11 and newer Windows 10).


ИЗМЕНЕНИЯ 1.7.8: в лаунчер добавлены модули logging.handlers, http.server, locale, winreg (без них приложение падало с ошибкой «No module named logging.handlers»); исправлено удаление через «Параметры Windows». На настоящей Windows сборка мной не запускалась.
