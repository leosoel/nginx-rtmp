from flask import Flask, render_template, request, jsonify, redirect, url_for
import subprocess
import os
import cv2
import numpy as np
from insightface.app import FaceAnalysis
from pathlib import Path
import argparse
import threading
from face_process.face_recognize import process_frame
from face_process.faces_enroll import enroll_from_image
from SQL.database_operate import load_known_faces

DATABASE_PATH = 'databases/known_faces.db'
THRESHOLD = 0.5

app = Flask(__name__, template_folder='html')

face_model = FaceAnalysis(name='buffalo_l')
face_model.prepare(ctx_id=0, det_size=(640, 640))

current_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
save_dir = os.path.join(current_dir, "save")

# 设置视频存储路径
VIDEO_DIR = os.path.join(save_dir, "save_video")

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/run", methods=["POST"])
def run_player():
    try:
        year = int(request.form["year"])
        month = int(request.form["month"])
        day = int(request.form["day"])
        hour = int(request.form["hour"])
        formatted_month = f"{month:02d}"
        formatted_day = f"{day:02d}"
        formatted_hour = f"{hour:02d}"
        merge_process = subprocess.Popen(
            ["python", "merge.py", 
             "--year", str(year),
             "--month", formatted_month,
             "--day", formatted_day,
             "--hour", formatted_hour],
            cwd=r"C:\nginx-rtmp\scripts" 
        )
        merge_process.wait(timeout=60)
        threading.Thread(
            target=start_player,
            args=(year, formatted_month, formatted_day, formatted_hour)
        ).start()
        return jsonify({
            "status": "success",
            "message": f"🎬 播放器已启动: {year}-{formatted_month}-{formatted_day} {formatted_hour}:00"
        }), 200
    except subprocess.TimeoutExpired:
        error_message = "❌ 错误: 视频合并耗时过长，请检查视频源或网络连接"
        return jsonify({
            "status": "error",
            "message": error_message
        }), 500
    except Exception as e:
        error_message = f"❌ 错误: {str(e)}"
        return jsonify({
            "status": "error",
            "message": error_message
        }), 500

def start_player(year, month, day, hour):
    cmd = [
        "python", "player.py",
        "--year", str(year),
        "--month", month,
        "--day", day,
        "--hour", hour
    ]
    subprocess.Popen(cmd)

@app.route("/run_processed", methods=["POST"])
def run_processed_player():
    try:
        year = int(request.form["year"])
        month = int(request.form["month"])
        day = int(request.form["day"])
        hour = int(request.form["hour"])
        formatted_month = f"{month:02d}"
        formatted_day = f"{day:02d}"
        formatted_hour = f"{hour:02d}"

        # 使用 pmerge.py 合并已处理视频
        pmerge_process = subprocess.Popen(
            ["python", "pmerge.py",
             "--year", str(year),
             "--month", formatted_month,
             "--day", formatted_day,
             "--hour", formatted_hour],
            cwd=r"C:\nginx-rtmp\scripts"
        )
        pmerge_process.wait(timeout=60)

        # 启动 proplayer.py 播放已处理视频
        threading.Thread(
            target=start_processed_player,
            args=(year, formatted_month, formatted_day, formatted_hour)
        ).start()

        return jsonify({
            "status": "success",
            "message": f"🎬 已处理视频播放器已启动: {year}-{formatted_month}-{formatted_day} {formatted_hour}:00"
        }), 200

    except subprocess.TimeoutExpired:
        error_message = "❌ 错误: 视频合并耗时过长，请检查视频源或网络连接"
        return jsonify({
            "status": "error",
            "message": error_message
        }), 500
    except Exception as e:
        error_message = f"❌ 错误: {str(e)}"
        return jsonify({
            "status": "error",
            "message": error_message
        }), 500


def start_processed_player(year, month, day, hour):
    cmd = [
        "python", "proplayer.py",
        "--year", str(year),
        "--month", month,
        "--day", day,
        "--hour", hour
    ]
    subprocess.Popen(cmd)

# 人脸识别相关路由
@app.route('/api/enroll', methods=['POST'])
def enroll():
    try:
        data = request.get_json()
        if data is None:
            return jsonify({
                "status": "error",
                "message": "未提供有效的JSON数据"
            }), 400
        
        image_path = data.get('image_path', '')
        name = data.get('name', '')
        
        if not os.path.exists(image_path):
            return jsonify({
                "status": "error",
                "message": "文件不存在!"
            }), 400
        
        if not name:
            return jsonify({
                "status": "error",
                "message": "姓名不能为空!"
            }), 400
        
        success = enroll_from_image(
            app=face_model,
            name=name,
            image_path=image_path,
            database_path=DATABASE_PATH
        )
        
        if success:
            return jsonify({
                "status": "success",
                "message": f"成功录入 {name} 的人脸信息!"
            }), 200
        else:
            return jsonify({
                "status": "error",
                "message": "未检测到人脸，录入失败"
            }), 400
    
    except Exception as e:
        error_message = f"人脸录入失败: {str(e)}"
        return jsonify({
            "status": "error",
            "message": error_message
        }), 500

@app.route('/api/process_video', methods=['POST'])
def process_video():
    try:
        video_path = request.form.get('video_path', '')
        output_path = request.form.get('output_path', '')
        
        if not video_path or not output_path:
            return jsonify({
                "status": "error",
                "message": "缺少必要的参数(video_path 或 output_path)"
            }), 400
        
        if not os.path.exists(video_path):
            return jsonify({
                "status": "error",
                "message": "视频不存在!"
            }), 400
        
        known_encodings, known_names = load_known_faces(DATABASE_PATH)
        if known_encodings is None or len(known_encodings) == 0:
            return jsonify({
                "status": "error",
                "message": "没有已知人脸信息，请先录入人脸!"
            }), 400
        
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return jsonify({
                "status": "error",
                "message": "无法打开视频"
            }), 400
        
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))

        frame_cnt = 0
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                break
            try:
                processed_frame, _, _ = process_frame(
                    app=face_model,
                    frame=frame,
                    known_face_encodings=known_encodings,
                    known_face_names=known_names,
                    threshold=THRESHOLD
                )
                out.write(processed_frame)
                frame_cnt += 1
                if frame_cnt % 20 == 0 or frame_cnt == total:
                    print(f"进度: {frame_cnt}/{total} ({100*frame_cnt/total:.1f}%)")

            except Exception as e:
                print(f"处理第 {frame_cnt} 帧出错: {e}")
                continue

        cap.release()
        out.release()
        cv2.destroyAllWindows()
        
        return jsonify({
            "status": "success",
            "message": "视频处理完成",
            "data": {
                "output_path": output_path,
                "processed_frames": frame_cnt,
                "total_frames": total
            }
        }), 200
    
    except Exception as e:
        error_message = f"视频处理失败: {str(e)}"
        return jsonify({
            "status": "error",
            "message": error_message
        }), 500

@app.route('/api/recognize_image', methods=['POST'])
def recognize_image():
    try:
        image_path = request.form.get('image_path', '')
        
        if not image_path:
            return jsonify({
                "status": "error",
                "message": "缺少图像路径参数"
            }), 400
        
        if not os.path.exists(image_path):
            return jsonify({
                "status": "error",
                "message": "图片不存在!"
            }), 400
        
        known_encodings, known_names = load_known_faces(DATABASE_PATH)
        if known_encodings is None or len(known_encodings) == 0:
            return jsonify({
                "status": "error",
                "message": "没有已知人脸信息，请先录入人脸!"
            }), 400
        
        img = cv2.imread(image_path)
        if img is None:
            return jsonify({
                "status": "error",
                "message": "无法读取图片"
            }), 400
        
        try:
            processed_img, _, _ = process_frame(
                app=face_model,
                frame=img,
                known_face_encodings=known_encodings,
                known_face_names=known_names,
                threshold=THRESHOLD
            )
            output_path = "processed_image.jpg"
            cv2.imwrite(output_path, processed_img)
            return jsonify({
                "status": "success",
                "message": "图片处理成功",
                "data": {
                    "output_path": output_path
                }
            }), 200
        except Exception as e:
            error_message = f"图片处理失败: {e}"
            return jsonify({
                "status": "error",
                "message": error_message
            }), 500
    
    except Exception as e:
        error_message = f"图片处理失败: {str(e)}"
        return jsonify({
            "status": "error",
            "message": error_message
        }), 500

@app.errorhandler(Exception)
def handle_exception(error):
    error_message = f"服务器内部错误: {str(error)}"
    return jsonify({
        "status": "error",
        "message": "服务器内部错误，请联系管理员"
    }), 500

if __name__ == "__main__":
    app.run(debug=True)
