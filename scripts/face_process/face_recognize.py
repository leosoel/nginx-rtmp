# @Author        : Justin Lee
# @Time          : 2025-3-27
import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont
from insightface.app import FaceAnalysis
import time


# 人脸状态跟踪类 (修复版)
class FaceStatusTracker:
    def __init__(self, retention_time=3):
        self.retention_time = retention_time  # 状态保留时间（秒）
        self.known_faces = {}  # 跟踪的已知人脸 {track_id: {'name': str, 'last_seen': timestamp, 'bbox': tuple}}
        self.next_track_id = 0  # 下一个跟踪ID

    def update(self, current_faces):
        """
        更新人脸状态：
        1. 为检测到的人脸分配或匹配跟踪ID
        2. 更新已知人脸的最后出现时间
        3. 清理过期的人脸状态
        """
        current_time = time.time()

        # 清理过期的人脸状态
        self._cleanup_expired(current_time)

        # 为当前检测到的人脸匹配跟踪ID
        updated_status = []
        for bbox, name in current_faces:
            # 将bbox转换为可哈希的元组
            bbox_tuple = tuple(bbox.astype(float))

            # 尝试匹配已知人脸
            track_id = self._match_known_face(bbox_tuple, current_time)

            if track_id is not None:
                # 更新已知人脸状态
                self.known_faces[track_id]['last_seen'] = current_time
                self.known_faces[track_id]['bbox'] = bbox_tuple
                name = self.known_faces[track_id]['name']  # 使用跟踪的姓名
            elif name != "Unknown":
                # 新的已知人脸，分配新ID
                track_id = self.next_track_id
                self.next_track_id += 1
                self.known_faces[track_id] = {
                    'name': name,
                    'last_seen': current_time,
                    'bbox': bbox_tuple
                }

            updated_status.append((bbox, name))

        return updated_status

    def _match_known_face(self, bbox_tuple, current_time):
        """通过位置匹配已知人脸（使用IOU匹配）"""
        x1, y1, x2, y2 = bbox_tuple
        current_area = (x2 - x1) * (y2 - y1)

        best_match_id = None
        best_iou = 0.0

        for track_id, face_info in self.known_faces.items():
            # 跳过过期的跟踪对象
            if current_time - face_info['last_seen'] > self.retention_time:
                continue

            # 计算IOU（交并比）
            prev_bbox = face_info['bbox']
            px1, py1, px2, py2 = prev_bbox
            prev_area = (px2 - px1) * (py2 - py1)

            # 计算交集
            inter_x1 = max(x1, px1)
            inter_y1 = max(y1, py1)
            inter_x2 = min(x2, px2)
            inter_y2 = min(y2, py2)

            if inter_x2 < inter_x1 or inter_y2 < inter_y1:
                continue

            inter_area = (inter_x2 - inter_x1) * (inter_y2 - inter_y1)
            union_area = current_area + prev_area - inter_area
            iou = inter_area / union_area if union_area > 0 else 0

            # 更新最佳匹配
            if iou > best_iou and iou > 0.3:  # IOU阈值设为0.3
                best_iou = iou
                best_match_id = track_id

        return best_match_id

    def _cleanup_expired(self, current_time):
        """清理过期的人脸状态"""
        expired_ids = [
            track_id for track_id, face_info in self.known_faces.items()
            if current_time - face_info['last_seen'] > self.retention_time
        ]

        for track_id in expired_ids:
            del self.known_faces[track_id]

    def get_active_known_faces(self):
        """获取当前活跃的已知人脸（包括被遮挡的）"""
        current_time = time.time()
        active_faces = []

        for face_info in self.known_faces.values():
            # 只返回未过期的跟踪对象
            if current_time - face_info['last_seen'] <= self.retention_time:
                # 将元组转换回NumPy数组
                active_faces.append((np.array(face_info['bbox']), face_info['name']))

        return active_faces


# 初始化人脸状态跟踪器
tracker = FaceStatusTracker(retention_time=3)  # 保持10秒状态


# 计算cos相似度（保持不变）
def cosine_similarity(known_faces, current_face, device):
    with torch.no_grad():
        known_faces = torch.tensor(known_faces, dtype=torch.float32).to(device)
        current_face = torch.tensor(current_face, dtype=torch.float32).to(device)

        known_faces_norm = torch.linalg.norm(known_faces, dim=1, keepdims=True).reshape(-1)
        current_face_norm = torch.linalg.norm(current_face, dim=0, keepdims=True)

        cos = torch.matmul(known_faces, current_face) / (known_faces_norm * current_face_norm)

        return cos.cpu().numpy()


# 识别人脸（保持不变）
def recognize_faces(app: FaceAnalysis,
                    frame,
                    known_face_encodings,
                    known_face_names,
                    threshold: float = 0.5,
                    batch_size: int = 1024) -> list:
    # 使用检测模型检测人脸
    faces = app.get(frame)

    # 设备选择
    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")

    # 和数据库已知人脸进行匹配
    face_names = []
    max_similarity_overall = 0
    for face in faces:
        name = "Unknown"
        max_similarity_overall = 0

        num_batches = len(known_face_encodings) // batch_size + (
            1 if len(known_face_encodings) % batch_size != 0 else 0)
        for i in range(num_batches):
            start_idx = i * batch_size
            end_idx = min(start_idx + batch_size, len(known_face_encodings))
            batch_encodings = known_face_encodings[start_idx:end_idx]

            similarities = cosine_similarity(batch_encodings, face.embedding, device)
            max_similarity_batch = np.max(similarities)

            if max_similarity_batch > max_similarity_overall:
                max_similarity_overall = max_similarity_batch
                if max_similarity_batch > threshold:
                    index_in_batch = np.argmax(similarities)
                    index = start_idx + index_in_batch
                    name = known_face_names[index]

        print(f"cos_similarity: {max_similarity_overall}")
        face_names.append((face.bbox, name))

    return face_names, max_similarity_overall


# 处理帧（添加状态跟踪）
def process_frame(app: FaceAnalysis,
                  frame,
                  known_face_encodings,
                  known_face_names,
                  threshold: float = 0.5):
    # 识别人脸
    current_faces, similarity = recognize_faces(
        app, frame, known_face_encodings, known_face_names, threshold
    )

    # 更新人脸状态
    updated_faces = tracker.update(current_faces)

    # 获取活跃的已知人脸（包括被遮挡的）
    active_known_faces = tracker.get_active_known_faces()

    # 提取当前帧检测到的人脸位置和名称
    face_locations = []
    face_names = []

    # 转换图像格式用于绘制
    pil_image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
    draw = ImageDraw.Draw(pil_image)

    try:
        font = ImageFont.truetype("msyhbd.ttc", 30)
    except:
        font = ImageFont.load_default()

    # 处理当前帧检测到的人脸
    for face in updated_faces:
        bbox, name = face

        # 确保bbox是有效的坐标值
        if isinstance(bbox, np.ndarray):
            # 将NumPy数组转换为Python列表或元组
            bbox = tuple(bbox.tolist())

        x1, y1, x2, y2 = [int(v) for v in bbox]

        # 记录位置和名称
        face_locations.append((x1, y1, x2, y2))
        face_names.append(name)

        # 绘制框
        draw.rectangle([x1, y1, x2, y2], outline=(255, 0, 0), width=2)

        # 绘制名称
        try:
            draw.text((x1, y2), name, font=font, fill=(0, 255, 0))
        except:
            draw.text((x1, y2), name, fill=(0, 255, 0))

    # 处理活跃的已知人脸（被遮挡的）
    for face in active_known_faces:
        bbox, name = face

        if isinstance(bbox, np.ndarray):
            bbox = tuple(bbox.tolist())

        x1, y1, x2, y2 = [int(v) for v in bbox]

        # 只绘制框，不记录位置和名称（因为这些不是当前帧检测到的）
        draw.rectangle([x1, y1, x2, y2], outline=(255, 255, 0), width=2)  # 使用不同颜色

        # 绘制名称
        try:
            draw.text((x1, y2), name, font=font, fill=(255, 255, 0))
        except:
            draw.text((x1, y2), name, fill=(255, 255, 0))

    # 转换回OpenCV格式
    processed_frame = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)

    return processed_frame, face_locations, face_names