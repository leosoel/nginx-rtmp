import os
import time
import subprocess
import threading

def save_video_from_rtsp(rtsp_path, save_dir):
    print(rtsp_path)
    print(save_dir)
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    ffm_shell= 'ffmpeg  -i '+rtsp_path+' -c:v copy  -f segment -segment_time 60 -reset_timestamps 1 -strftime 1 '+ save_dir+'/output_%Y-%m-%d-%H-%M.mp4'
    print(ffm_shell)
    os.system(ffm_shell)

rtsp_list=["rtsp://admin:12345678@192.168.1.4:10554/udp/av0_0"]

t=time.localtime()
t_name=str(t.tm_year)+'-'+"{:02d}".format(t.tm_mon)+"-"+"{:02d}".format(t.tm_mday)

for i in range(len(rtsp_list)):
    save_dir = r'D:/mysecret/rtsp/' + t_name
    save_dir += "/" + str(i)
    threading.Thread(target=save_video_from_rtsp, args=(rtsp_list[i], save_dir)).start()
