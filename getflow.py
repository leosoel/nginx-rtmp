import os
import subprocess

def run_ffmpeg_command():
    # 定义FFmpeg命令
    command = (
        'ffmpeg -i "rtsp://admin:12345678@192.168.1.4:10554/udp/av0_0" '
        '-c:v libx264 -preset slower -tune film -maxrate 3000k -bufsize 6000k '
        '-pix_fmt yuv420p -g 50 -c:a aac -b:a 128k -ac 2 -ar 44100 '
        '-hls_time 2 -hls_list_size 5 -hls_flags delete_segments -f hls '
        '"temp\\hls\\playlist.m3u8"'
    )
    
    # 执行命令
    try:
        print("开始执行FFmpeg命令...")
        subprocess.run(command, shell=True, check=True)
        print("FFmpeg命令执行完成。")
    except subprocess.CalledProcessError as e:
        print(f"执行FFmpeg命令时出错: {e}")

if __name__ == "__main__":
    # 确保当前目录下存在temp文件夹
    if not os.path.exists("temp"):
        os.makedirs("temp")
    if not os.path.exists("temp\\hls"):
        os.makedirs("temp\\hls")
    
    # 运行FFmpeg命令
    run_ffmpeg_command()