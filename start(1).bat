@echo off
chcp 65001
echo 正在启动 Nginx 和 FFmpeg...
echo.

:: 获取当前批处理文件的目录路径
set "SCRIPT_DIR=%~dp0"

:: 定义相对路径并转换为Nginx兼容的正斜杠格式
set "NGINX_DIR=%SCRIPT_DIR%"
set "HLS_PATH=%NGINX_DIR%temp\hls"
set "HTML_PATH=%NGINX_DIR%html"

:: 转换路径格式：反斜杠 -> 正斜杠
set "HLS_PATH=%HLS_PATH:\=/%"
set "HTML_PATH=%HTML_PATH:\=/%"

:: 切换到 scripts 目录并执行 app.py
cd /d "%SCRIPT_DIR%scripts"
start "" python app.py

:: 等待启动完成
timeout /t 10

:: 动态生成 Nginx 配置文件（使用转换后的路径）
(
    echo worker_processes  1;
    echo error_log  logs^/error.log info;
    echo.
    echo events {
    echo     worker_connections  1024;
    echo }
    echo.
    echo rtmp {
    echo     server {
    echo         listen 1935;
    echo         chunk_size 4096;
    echo.
    echo         application live {
    echo             live on;
    echo             record off;
    echo         }
    echo.
    echo         application hls {
    echo             live on;
    echo             hls on;
    echo             hls_path "%HLS_PATH%";  ^# 使用转换后的路径
    echo             hls_fragment 3s;
    echo             hls_playlist_length 60s;
    echo             hls_cleanup on;
    echo         }
    echo     }
    echo }
    echo.
    echo http {
    echo     include       mime.types;
    echo     default_type  application^/octet-stream;
    echo     sendfile      on;
    echo     keepalive_timeout  65;
    echo.
    echo     ^# 配置访问日志格式
    echo     log_format  main  ^'$remote_addr - ^$remote_user [^$time_local] "^$request" '
    echo                         ^'$status ^$body_bytes_sent "^$http_referer" '
    echo                         '"^$http_user_agent" "^$http_x_forwarded_for"^';
    echo.
    echo     server {
    echo         listen       80;
    echo         server_name  localhost;
    echo         access_log  logs^/access.log  main;  ^# 添加访问日志
    echo.
    echo         ^# ========== 静态文件服务 ==========
    echo         location / {
    echo             root   "%HTML_PATH%";  ^# 使用转换后的路径
    echo             index  index.html index.htm;
    echo             try_files ^$uri ^$uri/ /index.html;
    echo         }
    echo.
    echo         ^# ========== HLS 流服务 ==========
    echo         location /hls {
    echo             alias "%HLS_PATH%";  ^# 使用转换后的路径
    echo             add_header Cache-Control no-cache;
    echo             add_header Access-Control-Allow-Origin *;
    echo             types {
    echo                 application^/vnd.apple.mpegurl m3u8;
    echo                 video^/mp2t ts;
    echo             }
    echo         }
    echo.
    echo         ^# ========== Flask API 代理 ==========
    echo         location /api {
    echo             proxy_pass http://127.0.0.1:5000;  ^# Flask 默认运行在 5000 端口
    echo             proxy_set_header Host ^$host;
    echo             proxy_set_header X-Real-IP ^$remote_addr;
    echo             proxy_set_header X-Forwarded-For ^$proxy_add_x_forwarded_for;
    echo             proxy_set_header X-Forwarded-Proto ^$scheme;
    echo         }
    echo.
    echo         ^# ========== 后端直接代理 ==========
    echo         location /run {
    echo             proxy_pass http://127.0.0.1:5000/run;  ^# Flask 默认运行在 5000 端口
    echo             proxy_set_header Host ^$host;
    echo             proxy_set_header X-Real-IP ^$remote_addr;
    echo             proxy_set_header X-Forwarded-For ^$proxy_add_x_forwarded_for;
    echo         }
    echo.
    echo         ^# ========== 调试路由 ==========
    echo         location /debug {
    echo             add_header Content-Type text/plain;
    echo             return 200 "Nginx is working! Current time: ^$time_local";
    echo         }
    echo     }
    echo }
) > "%NGINX_DIR%conf\nginx.conf"

:: 切换到 Nginx-rtmp 目录
cd /d "%NGINX_DIR%"

:: 启动 Nginx
start "" nginx

:: 等待 Nginx 启动完成
timeout /t 5

:: 启动 FFmpeg
start "" cmd /c "ffmpeg -i "rtsp://admin:12345678@192.168.1.4:10554/udp/av0_0" -c:v libx264 -preset slower -tune film -maxrate 3000k -bufsize 6000k -pix_fmt yuv420p -g 50 -c:a aac -b:a 128k -ac 2 -ar 44100 -hls_time 2 -hls_list_size 5 -hls_flags delete_segments -f hls "temp\hls\playlist.m3u8""

:: 在浏览器中打开本地服务器
start "" http://localhost

timeout /t 1 >nul
start "" http://localhost

echo.
echo 脚本执行完成！
pause