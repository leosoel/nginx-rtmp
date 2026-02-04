@echo off
chcp 65001
echo 正在启动 Nginx 和 FFmpeg...
echo.

:: 切换到 Nginx-rtmp 目录
cd /d C:\nginx-rtmp

:: 启动 Nginx
start "" nginx

:: 等待 Nginx 启动完成
timeout /t 3

:: 切换到 scripts 目录并执行 getflow.py
cd /d C:\nginx-rtmp
start "flowApp" cmd /c "python getflow.py"

:: 切换到 scripts 目录并执行 app.py
cd /d C:\nginx-rtmp\scripts
start "FacemindApp" cmd /c "C:\ProgramData\anaconda3\Scripts\activate.bat facemind && python app.py"

:: 切换到 scripts 目录并执行 save.py
cd /d C:\nginx-rtmp\scripts
start "SaveApp" cmd /c "C:\ProgramData\anaconda3\Scripts\activate.bat facemind && python save.py"

:: 切换到 scripts 目录并执行 process.py
cd /d C:\nginx-rtmp\scripts
start "ProcessApp" cmd /c "C:\ProgramData\anaconda3\Scripts\activate.bat facemind && python process.py"

:: 在浏览器中打开本地服务器
start "" http://localhost

echo.
echo 脚本执行完成！
pause
