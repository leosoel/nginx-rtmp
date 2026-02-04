import os
import cv2
import numpy as np
from datetime import datetime, timedelta
from pathlib import Path
import threading
import queue
import time
import sqlite3
import csv

# 现在可以直接从当前目录的子模块导入
from insightface.app import FaceAnalysis
from face_process.face_recognize import process_frame
from SQL.database_operate import load_known_faces

# 获取当前脚本所在目录
script_dir = os.path.dirname(os.path.abspath(__file__))

# 数据库路径调整为当前目录下的databases
DATABASE_PATH = os.path.join(script_dir, 'databases', 'known_faces.db')
THRESHOLD = 0.5

# 确保数据库目录存在
os.makedirs(os.path.dirname(DATABASE_PATH), exist_ok=True)

# 打印数据库路径进行验证
print(f"数据库路径: {DATABASE_PATH}")

# 如果数据库文件不存在，创建一个空文件
if not os.path.exists(DATABASE_PATH):
    print("数据库文件不存在，创建空数据库文件...")
    open(DATABASE_PATH, 'a').close()
    print(f"已创建空数据库文件: {DATABASE_PATH}")


def apply_attention(face_encoding):
    """
    应用通道注意力机制
    :param face_encoding: 面部特征向量
    :return: 加权后的面部特征向量
    """
    # 假设 face_encoding 是一个一维向量
    # 计算每个通道的权重
    weights = np.tanh(face_encoding)  # 使用 tanh 激活函数计算权重
    weights = weights / np.sum(weights)  # 归一化权重
    # 加权特征向量
    weighted_encoding = face_encoding * weights
    return weighted_encoding


def draw_faces_on_frame(frame, faces_info, draw_names=True, color=(0, 0, 255)):
    """
    在帧上绘制人脸框和标签
    :param frame: 原始帧
    :param faces_info: 人脸信息列表，每个元素为(bbox, name)
    :param draw_names: 是否绘制名称
    :param color: 框的颜色 (B, G, R)
    :return: 绘制后的帧
    """
    for bbox, name in faces_info:
        x1, y1, x2, y2 = bbox
        # 绘制人脸框
        cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)

        # 只绘制名称（如果draw_names为True）
        if draw_names:
            cv2.putText(frame, name, (int(x1), int(y1) - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, color, 2)
    return frame


class PersonPresenceLogger:
    """记录人物出现状态的日志记录器，按小时分组"""

    def __init__(self, fps, video_start_time):
        self.fps = fps
        # 按小时分组存储记录: {hour: {name: {start_frame, last_seen_frame, presence_duration}}}
        self.presence_records = {}
        self.video_start_time = video_start_time  # 视频开始时间（绝对时间）
        self.lock = threading.Lock()

    def update_presence(self, name, frame_index):
        """更新人物的出现状态"""
        if name == "" or name == "Unknown":  # 跳过未知人物
            return

        # 计算当前帧对应的时间
        current_time = self.video_start_time + timedelta(seconds=frame_index / self.fps)
        hour_key = current_time.strftime("%Y-%m-%d_%H")

        with self.lock:
            if hour_key not in self.presence_records:
                self.presence_records[hour_key] = {}

            if name not in self.presence_records[hour_key]:
                # 新人物出现
                self.presence_records[hour_key][name] = {
                    'start_frame': frame_index,
                    'last_seen_frame': frame_index,
                    'presence_duration': 0
                }
            else:
                # 更新最后出现帧
                self.presence_records[hour_key][name]['last_seen_frame'] = frame_index

    def check_timeouts(self, current_frame_index):
        """检查超时并更新持续时间"""
        timeout_frames = 60 * self.fps  # 1分钟超时（帧数）
        results = []  # 存储已完成的人物记录

        # 计算当前帧对应的时间
        current_time = self.video_start_time + timedelta(seconds=current_frame_index / self.fps)
        current_hour = current_time.strftime("%Y-%m-%d_%H")

        with self.lock:
            # 只检查当前小时的记录
            if current_hour not in self.presence_records:
                return results

            to_remove = []
            for name, record in list(self.presence_records[current_hour].items()):
                # 计算自上次出现以来的帧数
                frames_since_last_seen = current_frame_index - record['last_seen_frame']

                if frames_since_last_seen > timeout_frames:
                    # 超时，结束记录
                    record['presence_duration'] = record['last_seen_frame'] - record['start_frame'] + 1

                    # 转换为时间（秒）
                    start_time_seconds = record['start_frame'] / self.fps
                    duration_seconds = record['presence_duration'] / self.fps

                    # 计算绝对时间
                    start_time_abs = self.video_start_time + timedelta(seconds=start_time_seconds)
                    end_time_abs = start_time_abs + timedelta(seconds=duration_seconds)

                    # 添加结果
                    results.append({
                        'name': name,
                        'start_frame': record['start_frame'],
                        'end_frame': record['last_seen_frame'],
                        'start_time': start_time_abs.strftime("%H:%M:%S"),  # 绝对时间
                        'end_time': end_time_abs.strftime("%H:%M:%S"),  # 绝对时间
                        'duration_seconds': round(duration_seconds, 2),
                        'hour_key': current_hour
                    })

                    to_remove.append(name)

            # 移除超时的人物
            for name in to_remove:
                del self.presence_records[current_hour][name]

        return results

    def finalize_records(self, total_frames):
        """完成所有记录并返回结果"""
        results = []

        # 计算视频结束时间
        end_time = self.video_start_time + timedelta(seconds=total_frames / self.fps)

        with self.lock:
            # 处理所有小时的记录
            for hour_key, hour_records in self.presence_records.items():
                for name, record in hour_records.items():
                    # 如果人物在视频结束时仍然存在
                    if record['presence_duration'] == 0:
                        record['presence_duration'] = record['last_seen_frame'] - record['start_frame'] + 1

                    # 转换为时间（秒）
                    start_time_seconds = record['start_frame'] / self.fps
                    duration_seconds = record['presence_duration'] / self.fps

                    # 计算绝对时间
                    start_time_abs = self.video_start_time + timedelta(seconds=start_time_seconds)
                    end_time_abs = start_time_abs + timedelta(seconds=duration_seconds)

                    # 添加记录
                    results.append({
                        'name': name,
                        'start_frame': record['start_frame'],
                        'end_frame': record['last_seen_frame'],
                        'start_time': start_time_abs.strftime("%H:%M:%S"),  # 绝对时间
                        'end_time': end_time_abs.strftime("%H:%M:%S"),  # 绝对时间
                        'duration_seconds': round(duration_seconds, 2),
                        'hour_key': hour_key
                    })

        # 清空记录
        self.presence_records.clear()

        return results


def save_presence_log(results, output_path):
    """将人物出现记录保存到CSV文件，按小时分组"""
    if not results:
        print("没有检测到任何人物出现记录")
        return None

    # 按小时分组结果
    grouped_results = {}
    for result in results:
        hour_key = result['hour_key']
        if hour_key not in grouped_results:
            grouped_results[hour_key] = []
        grouped_results[hour_key].append(result)

    # 构建日志目录
    log_dir = output_path.parent / "presence_logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    saved_files = []

    # 为每个小时创建单独的日志文件
    for hour_key, hour_results in grouped_results.items():
        # 构建日志文件名
        log_filename = f"presence_log_{hour_key}.csv"
        log_path = log_dir / log_filename

        # 检查文件是否已存在，如果存在则追加数据
        file_exists = log_path.exists()

        # 写入CSV文件
        with open(log_path, 'a', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['Name', 'Start Frame', 'End Frame', 'Start Time', 'End Time', 'Duration (seconds)']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            # 如果文件不存在，写入表头
            if not file_exists:
                writer.writeheader()

            for result in hour_results:
                writer.writerow({
                    'Name': result['name'],
                    'Start Frame': result['start_frame'],
                    'End Frame': result['end_frame'],
                    'Start Time': result['start_time'],  # 绝对时间 (HH:MM:SS)
                    'End Time': result['end_time'],  # 绝对时间 (HH:MM:SS)
                    'Duration (seconds)': result['duration_seconds']
                })

        saved_files.append(log_path)
        print(f"人物出现日志已保存/追加到: {log_path}")

    return saved_files


def parse_datetime_from_filename(filename):
    """从文件名解析日期时间"""
    # 文件名格式: output_YYYY-MM-DD-HH-MM.mp4
    parts = filename.split('_')[1].split('.')[0].split('-')
    year, month, day, hour, minute = map(int, parts)
    return datetime(year, month, day, hour, minute)


def process_single_video(video_path, output_path, skip_frames=1, num_workers=4):
    """处理单个视频文件（改进版）
    :param skip_frames: 跳过的帧数，1表示不跳过，2表示每2帧处理1帧
    :param num_workers: 工作线程数量
    """
    # 打印数据库路径进行验证
    print(f"加载数据库: {DATABASE_PATH}")

    # 检查数据库文件是否存在
    if not os.path.exists(DATABASE_PATH):
        print(f"数据库文件不存在: {DATABASE_PATH}")
        return False

    # 尝试加载已知人脸
    try:
        known_encodings, known_names = load_known_faces(DATABASE_PATH)
        if known_encodings is None or len(known_encodings) == 0:
            print("没有已知人脸信息，请先录入人脸!")
            return False
    except Exception as e:
        print(f"加载数据库失败: {e}")
        return False

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"无法打开视频: {video_path}")
        return False

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # 从文件名解析视频开始时间
    video_filename = os.path.basename(video_path)
    try:
        # 文件名格式: output_YYYY-MM-DD-HH-MM.mp4
        parts = video_filename.split('_')[1].split('.')[0].split('-')
        year, month, day, hour, minute = map(int, parts)
        video_start_time = datetime(year, month, day, hour, minute)
        print(f"解析视频开始时间: {video_start_time}")
    except Exception as e:
        print(f"解析视频开始时间失败: {e}, 使用当前时间")
        video_start_time = datetime.now()

    # 初始化人物出现记录器（添加视频开始时间参数）
    presence_logger = PersonPresenceLogger(fps, video_start_time)

    # 确保输出目录存在
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

    # 创建队列
    input_queue = queue.Queue(maxsize=100)  # 输入队列，限制大小防止内存溢出
    output_queue = queue.Queue()  # 输出队列，确保顺序

    # 线程安全的计数器
    processed_counter = 0
    counter_lock = threading.Lock()

    # 停止信号
    stop_event = threading.Event()

    # 工作线程函数
    def worker():
        while not stop_event.is_set():
            try:
                # 从输入队列获取任务，超时1秒检查停止信号
                frame_data = input_queue.get(timeout=1)
                frame_index, frame = frame_data

                try:
                    # 处理帧 - 检查返回值的类型
                    result = process_frame(
                        app=face_app,
                        frame=frame,
                        known_face_encodings=known_encodings,
                        known_face_names=known_names,
                        threshold=THRESHOLD
                    )

                    # 检查返回值类型
                    if isinstance(result, tuple) and len(result) == 3:
                        processed_frame, face_locations, face_names = result

                        # 构建人脸信息列表 (bbox, name)
                        faces_info = []
                        for location, name in zip(face_locations, face_names):
                            # 转换位置格式为(x1, y1, x2, y2)
                            x1, y1, x2, y2 = location
                            faces_info.append(((x1, y1, x2, y2), name))

                        # 更新人物出现状态
                        for _, name in faces_info:
                            presence_logger.update_presence(name, frame_index)
                    else:
                        # 如果返回值不是预期的元组，使用原始帧
                        print(f"第 {frame_index} 帧: process_frame返回了非预期的结果: {type(result)}")
                        processed_frame = frame
                        faces_info = []
                except Exception as e:
                    print(f"处理第 {frame_index} 帧出错: {e}")
                    processed_frame = frame  # 出错时使用原始帧
                    faces_info = []

                # 将结果放入输出队列
                output_queue.put((frame_index, processed_frame, faces_info))

                # 更新计数器
                with counter_lock:
                    nonlocal processed_counter
                    processed_counter += 1

                input_queue.task_done()
            except queue.Empty:
                # 超时，继续检查停止信号
                continue

    # 启动工作线程
    workers = []
    for _ in range(num_workers):
        t = threading.Thread(target=worker, daemon=True)
        t.start()
        workers.append(t)

    # 存储最近的人脸信息
    last_face_info = []
    frame_cnt = 0
    processed_frame_cnt = 0
    last_log_time = time.time()
    last_timeout_check = time.time()

    # 存储原始帧用于跳过帧的处理
    original_frames = {}

    # 存储所有人物出现记录
    all_presence_records = []

    print(f"开始处理视频: {video_path}")
    print(f"总帧数: {total_frames}, 跳帧设置: 每{skip_frames}帧处理1帧, 工作线程: {num_workers}")

    # 主循环：读取视频帧并分派任务
    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break

        # 保存原始帧用于后续处理
        original_frames[frame_cnt] = frame.copy()

        # 定期检查超时（每秒检查一次）
        current_time = time.time()
        if current_time - last_timeout_check > 1.0:  # 每秒检查一次超时
            last_timeout_check = current_time
            # 检查超时并移除超时人物
            timeout_records = presence_logger.check_timeouts(frame_cnt)
            if timeout_records:
                all_presence_records.extend(timeout_records)
                print(f"检测到超时人物: {', '.join([r['name'] for r in timeout_records])}")

        # 只处理需要识别的帧
        if frame_cnt % skip_frames == 0:
            # 将需要处理的帧放入队列
            try:
                input_queue.put((frame_cnt, frame.copy()), timeout=5)  # 使用副本防止修改
            except queue.Full:
                print("输入队列已满，等待处理...")
                time.sleep(0.1)

        frame_cnt += 1

        # 定期打印进度
        current_time = time.time()
        if current_time - last_log_time > 5.0:  # 每5秒打印一次进度
            last_log_time = current_time
            progress = frame_cnt / total_frames * 100
            print(f"读取进度: {frame_cnt}/{total_frames} ({progress:.1f}%) - "
                  f"已处理: {processed_counter}/{frame_cnt // skip_frames}帧")

    # 等待所有任务完成
    input_queue.join()

    # 通知工作线程退出
    stop_event.set()
    for w in workers:
        w.join(timeout=1.0)

    # 从输出队列收集已处理的帧（按顺序）
    processed_results = {}
    while not output_queue.empty():
        frame_index, processed_frame, face_info = output_queue.get()
        processed_results[frame_index] = (processed_frame, face_info)

    print(f"开始生成输出视频...")

    # 按顺序写入视频
    for i in range(frame_cnt):
        if i % skip_frames == 0:  # 处理过的帧
            if i in processed_results:
                frame_to_write, face_info = processed_results[i]
                # 更新最近的人脸信息
                last_face_info = face_info
                # 处理过的帧使用绿色框并显示名称
                frame_to_write = draw_faces_on_frame(frame_to_write, face_info,
                                                     draw_names=True, color=(0, 255, 0))
            else:
                # 如果没有处理结果，使用原始帧
                frame_to_write = original_frames[i]
            out.write(frame_to_write)
            processed_frame_cnt += 1
        else:  # 跳过的帧
            # 使用原始帧 + 最近的人脸信息
            frame_to_write = original_frames[i].copy()
            if last_face_info:
                # 跳过的帧使用红色框且不显示名称
                frame_to_write = draw_faces_on_frame(frame_to_write, last_face_info,
                                                     draw_names=False, color=(0, 255, 0))
            out.write(frame_to_write)

        # 释放内存
        if i in original_frames:
            del original_frames[i]

    cap.release()
    out.release()

    # 完成所有人物记录
    final_records = presence_logger.finalize_records(frame_cnt)
    all_presence_records.extend(final_records)

    # 保存人物出现日志（按小时分组）
    log_paths = save_presence_log(all_presence_records, Path(output_path))

    print(f"完成处理: 总帧数 {frame_cnt}, 处理帧数 {processed_frame_cnt}")
    print(f"结果保存在: {output_path}")

    if log_paths:
        print(f"人物日志保存在以下文件:")
        for path in log_paths:
            print(f"  - {path}")

    return True


def find_video_to_process():
    """查找需要处理的视频文件"""
    now = datetime.now()
    prev_time = now - timedelta(minutes=2)
    year, month, day = prev_time.year, prev_time.month, prev_time.day
    hour, minute = prev_time.hour, prev_time.minute

    # 构建输入和输出路径
    input_dir = Path(f"../save/save_video/{year}-{month:02d}-{day:02d}/0")
    output_dir = Path(f"../save/processed_video/{year}-{month:02d}-{day:02d}/0")

    # 构建文件名
    filename = f"output_{year}-{month:02d}-{day:02d}-{hour:02d}-{minute:02d}.mp4"
    video_path = input_dir / filename
    output_path = output_dir / filename

    return video_path, output_path


def process_available_videos(skip_frames=5, num_workers=7):
    """持续扫描并处理可用的视频文件"""
    print(f"使用跳帧设置: 每{skip_frames}帧处理1帧, 工作线程数: {num_workers}")

    while True:
        # 获取当前时间前2分钟对应的视频文件路径
        video_path, output_path = find_video_to_process()

        # 1. 检查输入视频是否存在
        if not video_path.exists():
            print(f"视频文件不存在: {video_path}，等待10秒后重试...")
            time.sleep(10)
            continue

        # 2. 检查输出视频是否已存在
        if output_path.exists():
            print(f"输出文件已存在: {output_path}，等待60秒后重试...")
            time.sleep(60)
            continue

        # 3. 确保输出目录存在
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # 4. 处理视频
        print(f"开始处理视频: {video_path} -> {output_path}")
        success = process_single_video(str(video_path), str(output_path), skip_frames, num_workers)

        if success:
            print(f"视频处理完成: {output_path}")
        else:
            print(f"视频处理失败: {video_path}")

        # 处理完成后短暂暂停，避免立即处理下一个视频
        time.sleep(5)


if __name__ == "__main__":
    # 初始化人脸识别模型
    face_app = FaceAnalysis(name='buffalo_l')
    face_app.prepare(ctx_id=-1, det_size=(640, 640))

    # 设置参数
    skip_frames = 6
    num_workers = 6  # 根据CPU核心数调整

    # 启动持续扫描和处理
    process_available_videos(skip_frames, num_workers)