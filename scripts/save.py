import os
import time
import subprocess
import threading

# 定义上一级目录下的 save 文件夹中的 save_video 文件夹
save_video_dir = os.path.join(os.path.dirname(os.getcwd()), "save", "save_video")

# 获取当前时间并格式化为文件夹名称
t = time.localtime()
t_name = f"{t.tm_year}-{t.tm_mon:02d}-{t.tm_mday:02d}"

def save_video_from_rtsp(rtsp_path, save_dir):
    print(rtsp_path)
    print(save_dir)
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    ffm_shell = f'ffmpeg -i {rtsp_path} -c:v copy -f segment -segment_time 60 -reset_timestamps 1 -strftime 1 {save_dir}/output_%Y-%m-%d-%H-%M.mp4'
    print(ffm_shell)
    os.system(ffm_shell)

rtsp_list = [
    "rtsp://admin:12345678@192.168.1.4:10554/udp/av0_0",
]

# 确保 save_video 文件夹存在
if not os.path.exists(save_video_dir):
    os.makedirs(save_video_dir)

for i in range(len(rtsp_list)):
    # 创建每个 RTSP 流的子文件夹
    save_dir = os.path.join(save_video_dir, t_name, str(i))
    start_time_func = time.time()
    threading.Thread(target=save_video_from_rtsp, args=(rtsp_list[i], save_dir)).start()
    endtime_fun = time.time()
    elapsed_fun = endtime_fun - start_time_func
    print(" elapsed_fun : ", elapsed_fun)