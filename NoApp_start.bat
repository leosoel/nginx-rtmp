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

:: 启动 FFmpeg
start "" cmd /c "ffmpeg -i "rtsp://admin:12345678@192.168.1.4:10554/udp/av0_0" -c:v libx264 -preset ultrafast -tune zerolatency -maxrate 1500k -bufsize 3000k -pix_fmt yuv420p -g 25 -c:a aac -b:a 64k -ac 2 -ar 44100 -hls_time 2 -hls_list_size 5 -hls_flags delete_segments -f hls "C:\nginx-rtmp\temp\hls\playlist.m3u8""

:: 在浏览器中打开本地服务器
start "" http://localhost

echo.
echo 脚本执行完成！
pause