# @Author        : Justin Lee
# @Time          : 2025-3-27

import cv2
from insightface.app import FaceAnalysis
from insightface.utils import face_align
from SQL.database_operate import add_face_to_database


'''
    人脸录入：
    把摄像头捕捉到的人脸，通过 InsightFace 提取特征向量，并存入数据库
'''



# 通过照片录入人脸（录入只支持一个图像一个人脸）
def enroll_from_image(app: FaceAnalysis, 
                      name: str, 
                      image_path: str, 
                      database_path: str):
    
    # 读取图像
    frame = cv2.imread(image_path)
    
    # 使用检测模型检测人脸
    faces = app.get(frame)
    
    # 判断是否检测到了人脸
    have_faces = len(faces) > 0
    # 如果检测到了人脸就录入
    if have_faces:
        # 获取对齐后的人脸图像
        face_image = face_align.norm_crop(img=frame, landmark=faces[0].kps)

        # 录入检测到的人脸
        add_face_to_database(face_image,
                             name,
                             faces[0].embedding,
                             database_path)

        # 截取人脸区域子图像
        x1, y1, x2, y2 = [int(v) for v in faces[0].bbox]
        # 输出检测到的人脸目标框到原始图像
        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 0, 255), 2)
        
    return frame, have_faces
    