import sys
import subprocess
from pathlib import Path
from PyQt5.QtWidgets import (QApplication, QMainWindow, QVBoxLayout, 
                            QHBoxLayout, QWidget, QPushButton, QSlider, 
                            QLabel, QMessageBox, QTableWidget, QTableWidgetItem,
                            QHeaderView, QSplitter, QAbstractItemView)
from PyQt5.QtCore import QUrl, Qt, QTimer, QSize, QPoint
from PyQt5.QtGui import QPainter, QPalette, QColor, QIcon, QPixmap, QImage, QFont
from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent
from PyQt5.QtMultimediaWidgets import QVideoWidget

import argparse
import os
import csv

class VideoPlayer(QMainWindow):
    def __init__(self, video_path, csv_path):
        super().__init__()
        self.video_path = Path(video_path)
        self.csv_path = Path(csv_path)
        self.current_time = 0
        self.total_time = 0
        self.is_fullscreen = False
        self.setup_ui()

    def setup_ui(self):
        """初始化播放器界面"""
        self.setWindowTitle(f"播放器 - {self.video_path.name}")
        self.setGeometry(100, 100, 1200, 800)  # 增大窗口尺寸以容纳表格

        # 设置渐变背景
        self.setStyleSheet("""
            VideoPlayer {
                background-color: qlineargradient(x1: 0, y1: 0, x2: 1, y2: 0,
                                                  stop: 0 #FFD700, stop: 0.5 #FF6347, stop: 1 #9370DB);
            }
        """)

        # 主水平布局
        main_h_layout = QHBoxLayout()
        
        # 左侧视频区域
        video_layout = QVBoxLayout()
        
        try:
            self.use_vlc = False
            self.media_player = QMediaPlayer()
            self.video_widget = QVideoWidget()
            self.media_player.setVideoOutput(self.video_widget)

            # 设置视频显示区域的样式
            self.video_widget.setStyleSheet("background-color: black; border-radius: 8px;")
            video_layout.addWidget(self.video_widget, 10)  # 设置视频区域的伸缩因子为10
        except Exception as e:
            print(f"使用QMediaPlayer失败: {e}")
            self.fallback_to_vlc()
            if hasattr(self, 'vlc_frame'):
                video_layout.addWidget(self.vlc_frame, 10)

        # 控制按钮
        self.play_button = QPushButton()
        self.play_button.clicked.connect(self.toggle_play)
        self.play_button.setFixedSize(QSize(50, 50))  # 设置按钮大小
        self.play_button.setStyleSheet("QPushButton { background-color: #FFB6C1; border-radius: 20px; border: none; }"
                                      "QPushButton:hover { background-color: #FFC0CB; }")

        # 设置播放按钮初始图标为播放图标
        self.set_play_icon(self.play_button, "play")

        # 快进按钮
        self.forward_button = QPushButton("快进")
        self.forward_button.clicked.connect(self.forward_10s)
        self.forward_button.setFixedSize(QSize(60, 30))  # 设置按钮大小
        self.forward_button.setStyleSheet("QPushButton { background-color: #FFB6C1; color: #333333; border: none; border-radius: 4px; }"
                                        "QPushButton:hover { background-color: #FFC0CB; }")

        # 全屏按钮
        self.fullscreen_button = QPushButton("全屏")
        self.fullscreen_button.clicked.connect(self.toggle_fullscreen)
        self.fullscreen_button.setFixedSize(QSize(60, 30))  # 设置按钮大小
        self.fullscreen_button.setStyleSheet("QPushButton { background-color: #FFB6C1; color: #333333; border: none; border-radius: 4px; }"
                                           "QPushButton:hover { background-color: #FFC0CB; }")

        # 创建一个水平布局用于放置按钮
        button_layout = QHBoxLayout()
        button_layout.addWidget(self.forward_button)
        button_layout.addWidget(self.play_button)
        button_layout.addWidget(self.fullscreen_button)

        # 进度条
        self.position_slider = QSlider(Qt.Horizontal)
        self.position_slider.setRange(0, 100)
        self.position_slider.sliderMoved.connect(self.set_position)
        self.position_slider.setStyleSheet("""
            QSlider::groove:horizontal {
                height: 8px;
                background: rgba(255, 255, 255, 0.3);
                border-radius: 4px;
            }
            QSlider::handle:horizontal {
                background: white;
                width: 16px;
                height: 16px;
                border-radius: 8px;
            }
            QSlider::sub-page:horizontal {
                background: #FF6347;
                border-radius: 4px;
            }
        """)

        # 时间显示
        self.time_label = QLabel("00:00:00 / 00:00:00")
        self.time_label.setStyleSheet("color: white; font-size: 14px; font-weight: bold;")

        # 创建一个垂直布局用于放置进度条和时间显示
        control_layout = QVBoxLayout()
        control_layout.addLayout(button_layout)
        control_layout.addWidget(self.position_slider)
        control_layout.addWidget(self.time_label)
        
        # 将控制布局添加到视频布局中
        video_layout.addLayout(control_layout)
        
        # 创建左侧视频容器
        video_container = QWidget()
        video_container.setLayout(video_layout)
        video_container.setStyleSheet("background-color: rgba(0, 0, 0, 0.7); border-radius: 10px; padding: 10px;")

        # 右侧CSV表格区域
        csv_container = QWidget()
        csv_layout = QVBoxLayout()
        csv_container.setLayout(csv_layout)
        csv_container.setStyleSheet("background-color: rgba(255, 255, 255, 0.9); border-radius: 10px; padding: 10px;")
        
        # 添加标题
        csv_title = QLabel(f"人员检测记录: {self.csv_path.name}")
        csv_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #333; margin-bottom: 10px;")
        csv_title.setAlignment(Qt.AlignCenter)
        csv_layout.addWidget(csv_title)
        
        # 创建表格
        self.table = QTableWidget()
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: white;
                gridline-color: #e0e0e0;
                border: none;
                font-size: 12px;
            }
            QHeaderView::section {
                background-color: #FF6347;
                color: white;
                font-weight: bold;
                padding: 4px;
                border: none;
            }
            QTableWidget::item {
                padding: 4px;
            }
            QTableWidget::item:selected {
                background-color: #FFB6C1;
                color: black;
            }
        """)
        
        # 设置表格属性
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        
        # 加载CSV数据
        self.load_csv_data()
        
        csv_layout.addWidget(self.table)
        
        # 使用分割器让用户可以调整左右区域大小
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(video_container)
        splitter.addWidget(csv_container)
        splitter.setSizes([800, 400])  # 初始比例
        
        main_h_layout.addWidget(splitter)
        
        container = QWidget()
        container.setLayout(main_h_layout)
        self.setCentralWidget(container)

        self.load_video()

        # 定时器用于更新滑动条位置和时间显示
        self.timer = QTimer()
        self.timer.setInterval(1000)  # 每秒更新一次
        self.timer.timeout.connect(self.update_position)
        self.timer.start()

        # 确保视频加载完成后进入全屏
        if hasattr(self, 'media_player'):
            self.media_player.play()  # 先播放视频
            self.media_player.pause()  # 然后暂停，确保视频加载
            QTimer.singleShot(100, self.enter_fullscreen)  # 延迟进入全屏

    def enter_fullscreen(self):
        """进入全屏模式"""
        self.showFullScreen()
        self.is_fullscreen = True

    def set_play_icon(self, button, mode):
        """设置播放/暂停按钮图标"""
        pixmap = QPixmap(24, 24)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)

        if mode == "play":
            # 绘制三角形播放图标
            painter.setBrush(QColor(255, 255, 255))
            painter.setPen(Qt.NoPen)
            points = [QPoint(6, 6), QPoint(18, 12), QPoint(6, 18)]
            painter.drawPolygon(points)
        else:
            # 绘制双竖杠暂停图标
            painter.setBrush(QColor(255, 255, 255))
            painter.setPen(Qt.NoPen)
            painter.drawRect(6, 8, 2, 8)
            painter.drawRect(14, 8, 2, 8)

        painter.end()
        icon = QIcon(pixmap)
        button.setIcon(icon)
        button.setIconSize(QSize(24, 24))

    def fallback_to_vlc(self):
        """回退到VLC播放"""
        try:
            import vlc
            self.use_vlc = True
            self.instance = vlc.Instance()
            self.player = self.instance.media_player_new()

            # 创建VLC渲染窗口
            from PyQt5.QtWidgets import QFrame
            self.vlc_frame = QFrame()
            self.vlc_frame.setStyleSheet("background-color: black; border-radius: 8px;")
            if sys.platform.startswith('win'):
                self.player.set_hwnd(self.vlc_frame.winId())
            else:
                self.player.set_xwindow(self.vlc_frame.winId())
        except ImportError:
            QMessageBox.critical(self, "错误", "需要安装VLC或PyQt5多媒体组件")
            sys.exit(1)

    def ensure_playable(self, video_path):
        """确保视频可播放，必要时转码"""
        if not self.check_video(video_path):
            converted_path = video_path.parent / f"converted_{video_path.name}"
            self.convert_video(video_path, converted_path)
            return converted_path
        return video_path

    def check_video(self, video_path):
        """检查视频是否可播放"""
        try:
            result = subprocess.run(
                ['ffprobe', '-v', 'error', str(video_path)],
                stderr=subprocess.PIPE,
                stdout=subprocess.PIPE
            )
            return result.returncode == 0
        except:
            return False

    def convert_video(self, input_path, output_path):
        """使用FFmpeg转码视频"""
        cmd = [
            'ffmpeg', '-i', str(input_path),
            '-c:v', 'libx264', '-preset', 'fast', '-crf', '23',
            '-c:a', 'aac', '-b:a', '128k',
            '-movflags', '+faststart',
            '-y', str(output_path)
        ]
        try:
            result = subprocess.run(cmd, check=True, stderr=subprocess.PIPE, text=True)
            print(f"转码成功: {output_path}")
        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "转码失败", f"错误: {e.stderr}")
            print(f"转码失败: {e.stderr}")
            sys.exit(1)

    def load_video(self):
        """加载视频文件"""
        if self.use_vlc:
            media = self.instance.media_new(str(self.video_path))
            self.player.set_media(media)
            # 不立即播放，保持暂停状态
            # 确保获取到正确的视频时长
            while self.player.get_length() <= 0:
                QApplication.processEvents()
            self.total_time = self.player.get_length() // 1000
            self.position_slider.setMaximum(self.total_time)
            self.time_label.setText(f"{self.format_time(0)} / {self.format_time(self.total_time)}")
        else:
            self.media_player.setMedia(QMediaContent(QUrl.fromLocalFile(str(self.video_path))))
            # 不立即播放，保持暂停状态
            # 确保获取到正确的视频时长
            while self.media_player.duration() <= 0:
                QApplication.processEvents()
            self.total_time = self.media_player.duration() // 1000
            self.position_slider.setMaximum(self.total_time)
            self.time_label.setText(f"{self.format_time(0)} / {self.format_time(self.total_time)}")

    def toggle_play(self):
        """切换播放/暂停状态"""
        if self.use_vlc:
            if self.player.is_playing():
                self.player.pause()
                self.set_play_icon(self.play_button, "play")
            else:
                self.player.play()
                self.set_play_icon(self.play_button, "pause")
        else:
            if self.media_player.state() == QMediaPlayer.PlayingState:
                self.media_player.pause()
                self.set_play_icon(self.play_button, "play")
            else:
                self.media_player.play()
                self.set_play_icon(self.play_button, "pause")

    def update_position(self):
        """更新滑动条位置和时间显示"""
        if self.use_vlc:
            try:
                import vlc
                current = self.player.get_time() // 1000 if self.player.get_state() != vlc.State.Stopped else 0
                self.current_time = current
                self.position_slider.setValue(current)
                self.time_label.setText(f"{self.format_time(current)} / {self.format_time(self.total_time)}")
            except Exception as e:
                print(f"更新VLC位置失败: {e}")
        else:
            try:
                current = self.media_player.position() // 1000 if self.media_player.state() != QMediaPlayer.StoppedState else 0
                self.current_time = current
                self.position_slider.setValue(current)
                self.time_label.setText(f"{self.format_time(current)} / {self.format_time(self.total_time)}")
            except Exception as e:
                print(f"更新QMediaPlayer位置失败: {e}")

    def set_position(self, position):
        """设置播放位置"""
        if self.use_vlc:
            if self.total_time > 0:
                # 临时关闭定时器更新，防止冲突
                self.timer.stop()
                # 添加错误处理，防止设置时间失败
                try:
                    self.player.set_time(position * 1000)
                    self.current_time = position
                except Exception as e:
                    print(f"设置VLC时间失败: {e}")
                finally:
                    self.timer.start()
        else:
            if self.media_player.duration() > 0:
                self.timer.stop()
                # 添加错误处理，防止设置位置失败
                try:
                    self.media_player.setPosition(position * 1000)
                    self.current_time = position
                except Exception as e:
                    print(f"设置QMediaPlayer位置失败: {e}")
                finally:
                    self.timer.start()

        # 更新时间显示
        self.time_label.setText(f"{self.format_time(position)} / {self.format_time(self.total_time)}")

    def format_time(self, seconds):
        """将秒数格式化为时:分:秒"""
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def forward_10s(self):
        """快进10秒"""
        if self.use_vlc:
            try:
                current = self.player.get_time() // 1000
                new_position = min(current + 10, self.total_time)
                self.player.set_time(new_position * 1000)
                self.current_time = new_position
                self.position_slider.setValue(new_position)
                self.time_label.setText(f"{self.format_time(new_position)} / {self.format_time(self.total_time)}")
            except Exception as e:
                print(f"快进失败: {e}")
        else:
            try:
                current = self.media_player.position() // 1000
                new_position = min(current + 10, self.total_time)
                self.media_player.setPosition(new_position * 1000)
                self.current_time = new_position
                self.position_slider.setValue(new_position)
                self.time_label.setText(f"{self.format_time(new_position)} / {self.format_time(self.total_time)}")
            except Exception as e:
                print(f"快进失败: {e}")

    def toggle_fullscreen(self):
        """切换全屏"""
        if self.is_fullscreen:
            self.showNormal()
        else:
            self.showFullScreen()
        self.is_fullscreen = not self.is_fullscreen

    def load_csv_data(self):
        """加载并展示CSV数据"""
        if not self.csv_path.exists():
            QMessageBox.warning(self, "文件缺失", f"CSV文件不存在: {self.csv_path}")
            return
            
        try:
            with open(self.csv_path, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                data = list(reader)
                
                if not data:
                    return
                    
                # 设置表格行列
                self.table.setColumnCount(len(data[0]))
                self.table.setRowCount(len(data) - 1)  # 减去标题行
                
                # 设置表头
                headers = data[0]
                self.table.setHorizontalHeaderLabels(headers)
                
                # 填充数据
                for i, row in enumerate(data[1:]):
                    for j, cell in enumerate(row):
                        item = QTableWidgetItem(cell)
                        # 为特定列设置不同颜色
                        if j == 0:  # 时间列
                            item.setForeground(QColor(0, 100, 0))
                        elif j == 1:  # 状态列
                            if "进入" in cell:
                                item.setForeground(QColor(0, 0, 200))
                            elif "离开" in cell:
                                item.setForeground(QColor(200, 0, 0))
                        self.table.setItem(i, j, item)
                
                # 调整列宽和行高
                self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
                self.table.verticalHeader().setDefaultSectionSize(30)
                
                # 设置列宽模式，使时间列稍宽
                if len(headers) > 0:
                    self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
                    self.table.setColumnWidth(0, 180)
                
                # 自动滚动到最后一行（最新数据）
                self.table.scrollToBottom()
                
        except Exception as e:
            QMessageBox.critical(self, "CSV加载错误", f"无法加载CSV文件: {str(e)}")


def parse_arguments():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(description='视频播放器')
    parser.add_argument('--year', type=str, required=True, help='4位年份')
    parser.add_argument('--month', type=str, required=True, help='月份 (1-12)，格式为两位数字（如07）')
    parser.add_argument('--day', type=str, required=True, help='日期 (1-31)，格式为两位数字（如07）')
    parser.add_argument('--hour', type=str, required=True, help='小时 (0-23)，格式为两位数字（如07）')
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_arguments()
    
    year = args.year
    month = args.month
    day = args.day
    hour = args.hour

    # 获取当前目录
    current_dir = os.getcwd()  # 获取当前工作目录
    base_dir = Path(os.path.dirname(current_dir))
    video_dir = base_dir / "save" / "pmerged_video"  # 新路径

    
    video_path = video_dir / f"merged_{year}_{int(month):02d}_{int(day):02d}_{int(hour):02d}.mp4"
    
    # 构建CSV文件路径
    source_dir = base_dir / "save" / "processed_video"
    date_folder = f"{year}-{month}-{day}"
    csv_dir = source_dir / date_folder / "0" / "presence_logs"
    csv_filename = f"presence_log_{year}-{month}-{day}_{hour}.csv"
    csv_path = csv_dir / csv_filename

    print(f"视频路径: {video_path}")
    print(f"CSV路径: {csv_path}")
    
    # 检查文件是否存在
    if not video_path.exists():
        print(f"错误: 视频文件不存在 - {video_path}")
        sys.exit(1)
    
    # 启动播放器应用
    app = QApplication(sys.argv)
    
    # 设置应用字体
    font = QFont("Microsoft YaHei", 9)  # 使用微软雅黑字体
    app.setFont(font)
    
    player = VideoPlayer(video_path, csv_path)
    player.show()
    sys.exit(app.exec_())