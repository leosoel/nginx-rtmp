import os
import argparse
import subprocess
import sys

def merge_with_ffmpeg(source_dir, target_dir, year, month, day, hour):
    # 构造文件名匹配模式
    
    date_folder = f"{year}-{month}-{day}"
    source_dir = os.path.join(source_dir, date_folder, "0")

    file_pattern = f"output_{year}-{month}-{day}-{hour}"
    
    # 检查源路径是否存在
    if not os.path.exists(source_dir):
        print(f"源路径不存在: {source_dir}")
        sys.exit(1)
    
    # 确保目标目录存在
    os.makedirs(target_dir, exist_ok=True)
    
    # 查找匹配的MP4文件并按名称排序
    matching_files = []
    try:
        for f in os.listdir(source_dir):
            if f.startswith(file_pattern) and f.endswith('.mp4'):
                matching_files.append(os.path.join(source_dir, f))
        matching_files.sort()
    except FileNotFoundError:
        print(f"没有找到匹配 {file_pattern} 的MP4文件")
        sys.exit(1)
    
    if not matching_files:
        print(f"没有找到匹配 {file_pattern} 的MP4文件")
        sys.exit(1)
    
    # 构造输出文件名
    output_filename = f"merged_{year}_{month}_{day}_{hour}.mp4"
    output_path = os.path.join(target_dir, output_filename)
    
    # 创建临时文件列表
    list_file = os.path.join(target_dir, "file_list.txt")
    with open(list_file, 'w') as f:
        for file in matching_files:
            f.write(f"file '{file}'\n")
    
    # 使用FFmpeg合并视频
    try:
        cmd = [
            'ffmpeg',
            '-f', 'concat',
            '-safe', '0',
            '-i', list_file,
            '-c', 'copy',
            output_path,
            '-y'  
        ]
        subprocess.run(cmd, check=True)
        print(f"视频已成功合并到: {output_path}")
    except subprocess.CalledProcessError as e:
        print(f"FFmpeg合并失败: {e}")
        sys.exit(1)
    finally:
        # 删除临时文件
        if os.path.exists(list_file):
            os.remove(list_file)

def main():
    parser = argparse.ArgumentParser(description='合并指定日期时间的MP4文件')
    parser.add_argument('--year', type=str, required=True, help='年份，如2023')
    parser.add_argument('--month', type=str, required=True, help='月份，1-12，格式为两位数字（如07）')
    parser.add_argument('--day', type=str, required=True, help='日期，1-31，格式为两位数字（如07）')
    parser.add_argument('--hour', type=str, required=True, help='小时，0-23，格式为两位数字（如07）')
    
    args = parser.parse_args()
    
    # 获取当前脚本的上一级目录
    current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    save_dir = os.path.join(current_dir, "save")
    
    # 设置源目录和目标目录
    source_base = os.path.join(save_dir, "processed_video")
    target_dir = os.path.join(save_dir, "pmerged_video")
    
    merge_with_ffmpeg(source_base, target_dir, args.year, args.month, args.day, args.hour)

if __name__ == "__main__":
    main()