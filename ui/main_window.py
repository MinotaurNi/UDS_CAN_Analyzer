import re
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                               QSplitter, QTabWidget, QTreeWidget, QTreeWidgetItem,
                               QTableWidget, QTableWidgetItem, QTextEdit, 
                               QPushButton, QFileDialog, QStatusBar, QLabel,
                               QMenuBar, QMenu, QMessageBox,QProgressDialog,QToolBar,
                               QCheckBox,QLineEdit)
from PySide6.QtCore import Qt, QTimer, Signal, QThread
from PySide6.QtGui import QAction, QFont,QColor
import pandas as pd
import numpy as np
from datetime import datetime
from core.can_parser import CANParser
from core.uds_analyzer import UDSAnalyzer
from core.error_detector import ErrorDetector
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from typing import List, Dict, Any, Optional, Tuple, Union
import os

class AnalysisThread(QThread):
    """后台分析线程"""
    analysis_completed = Signal(dict)
    progress_updated = Signal(int)
    
    def __init__(self, file_path, parser_type="CAN"):
        super().__init__()
        self.file_path = file_path
        self.parser_type = parser_type
        self._is_running = True
        
    def run(self):
        try:
            print(f"[DEBUG] AnalysisThread 开始运行，文件: {self.file_path}")
            
            # 步骤1: 解析文件
            self.progress_updated.emit(10)
            
            file_ext = self.file_path.split('.')[-1].lower()
            
            if file_ext == 'csv':
                print(f"[DEBUG] 使用CSV解析器")
                messages = self._parse_csv_file(self.file_path)
                print(f"[DEBUG] CSV解析完成，消息数量: {len(messages) if messages else 0}")
            else:
                # 处理其他格式
                if self.parser_type == "CAN":
                    parser = CANParser()
                else:
                    parser = UDSAnalyzer()
                messages = parser.parse_file(self.file_path)
            
            if not self._is_running:
                return
                
            print(f"[DEBUG] 解析完成，消息数量: {len(messages)}")
            
            # 检查消息数据
            if not messages:
                print(f"[ERROR] 没有解析到任何消息数据")
                results = {
                    'messages': [],
                    'errors': [],
                    'statistics': {},
                    'stats': {},
                    'status': 'no_data'
                }
                self.analysis_completed.emit(results)
                return
            
            # 检查第一条消息的结构
            if messages:
                print(f"[DEBUG] 第一条消息的结构: {messages[0].keys()}")
                print(f"[DEBUG] 第一条消息示例: {messages[0]}")
            
            self.progress_updated.emit(40)
            
            # 步骤2: 尝试使用ErrorDetector，但无论如何保留原始消息
            try:
                print(f"[DEBUG] 尝试使用ErrorDetector...")
                detector = ErrorDetector()
                detector_results = detector.analyze(messages)
                print(f"[DEBUG] ErrorDetector返回结果类型: {type(detector_results)}")
                
                # 确保结果中有errors字段
                if isinstance(detector_results, dict):
                    errors = detector_results.get('errors', [])
                    statistics = detector_results.get('statistics', {})
                    status = detector_results.get('status', 'success')
                    
                    # 创建结果，但使用原始消息而不是ErrorDetector可能返回的
                    results = {
                        'messages': messages,  # 总是使用原始消息
                        'errors': errors,
                        'statistics': statistics,
                        'stats': statistics.copy(),
                        'status': status
                    }
                    print(f"[DEBUG] 从ErrorDetector提取了 {len(errors)} 个错误")
                else:
                    print(f"[WARNING] ErrorDetector返回的不是字典")
                    results = {
                        'messages': messages,
                        'errors': [],
                        'statistics': {},
                        'stats': {},
                        'status': 'success'
                    }
            except Exception as e:
                print(f"[WARNING] ErrorDetector失败，使用直接处理: {e}")
                import traceback
                traceback.print_exc()
                # 创建基础结果结构
                results = {
                    'messages': messages,
                    'errors': [],
                    'statistics': {},
                    'stats': {},
                    'status': 'success'
                }
            
            print(f"[DEBUG] 处理完成，结果消息数量: {len(results.get('messages', []))}")
            print(f"[DEBUG] 结果包含的键: {results.keys()}")
            
            self.progress_updated.emit(70)
            
            # 步骤3: 后处理
            print(f"[DEBUG] 开始后处理...")
            #results = self._post_process_results(results)
            
            print(f"[DEBUG] 后处理完成，最终消息数量: {len(results.get('messages', []))}")
            
            # 调试：检查结果
            print(f"[DEBUG] 最终结果结构:")
            for key, value in results.items():
                if isinstance(value, list):
                    print(f"  {key}: 列表，长度={len(value)}")
                elif isinstance(value, dict):
                    print(f"  {key}: 字典，键={list(value.keys())}")
                else:
                    print(f"  {key}: {type(value)}")
            
            self.progress_updated.emit(100)
            print(f"[DEBUG] 发送分析完成信号...")
            self.analysis_completed.emit(results)
            
        except Exception as e:
            import traceback
            error_msg = f"分析过程中出错:\n{str(e)}\n\n详细跟踪:\n{traceback.format_exc()}"
            print(f"[DEBUG] 分析异常: {error_msg}")
            self.analysis_completed.emit({"error": error_msg})
    
    def _analyze_problem_messages(self, messages):
        """分析问题报文"""
        problem_messages = []
        
        # 如果没有消息，直接返回空列表
        if not messages:
            return problem_messages
        
        try:
            # 检查时间间隔异常
            message_timestamps = {}
            for i, msg in enumerate(messages):
                msg_id = msg.get('id', 'unknown')
                timestamp = msg.get('timestamp', 0)
                
                if msg_id not in message_timestamps:
                    message_timestamps[msg_id] = []
                message_timestamps[msg_id].append((i, timestamp))
            
            # 分析每个ID的时间间隔
            for msg_id, timestamps in message_timestamps.items():
                if len(timestamps) > 1:
                    timestamps.sort(key=lambda x: x[1])
                    intervals = []
                    for j in range(1, len(timestamps)):
                        interval = timestamps[j][1] - timestamps[j-1][1]
                        intervals.append(interval)
                    
                    if intervals:
                        avg_interval = sum(intervals) / len(intervals)
                        # 检查是否有异常间隔（超过平均值的2倍）
                        for j, interval in enumerate(intervals):
                            if interval > avg_interval * 2 and interval > 0.1:  # 超过2倍且大于100ms
                                msg_index = timestamps[j+1][0]
                                problem = {
                                    'index': msg_index,
                                    'id': msg_id,
                                    'type': 'TIMING_ANOMALY',
                                    'description': f'ID {msg_id} 时间间隔异常: {interval:.3f}s (平均: {avg_interval:.3f}s)',
                                    'severity': 'WARNING',
                                    'interval': interval,
                                    'avg_interval': avg_interval,
                                    'ratio': interval / avg_interval if avg_interval > 0 else 0
                                }
                                problem_messages.append(problem)
                                messages[msg_index]['is_problem'] = True
                                messages[msg_index]['problem_type'] = 'TIMING_ANOMALY'
            
            # 检查数据长度异常
            for i, msg in enumerate(messages):
                data_hex = msg.get('data_hex', '')
                if data_hex:
                    clean_data = data_hex.replace(' ', '')
                    data_length = len(clean_data) // 2
                else:
                    data_length = 0
                
                dlc = msg.get('dlc', msg.get('length', 0))
                
                if dlc > 0 and data_length != dlc:
                    problem = {
                        'index': i,
                        'id': msg.get('id', 'unknown'),
                        'type': 'LENGTH_MISMATCH',
                        'description': f'ID {msg.get("id", "unknown")} 数据长度不匹配: DLC={dlc}, 实际长度={data_length}',
                        'severity': 'ERROR',
                        'expected_length': dlc,
                        'actual_length': data_length
                    }
                    problem_messages.append(problem)
                    msg['is_problem'] = True
                    msg['problem_type'] = 'LENGTH_MISMATCH'
            
            # 检查重复报文
            recent_messages = {}
            duplicate_window = 0.05  # 50ms内重复视为问题
            
            for i, msg in enumerate(messages):
                msg_id = msg.get('id', 'unknown')
                data_hex = msg.get('data_hex', '')
                timestamp = msg.get('timestamp', 0)
                
                key = (msg_id, data_hex)
                if key in recent_messages:
                    last_time = recent_messages[key]
                    if timestamp - last_time < duplicate_window:
                        problem = {
                            'index': i,
                            'id': msg_id,
                            'type': 'DUPLICATE_MESSAGE',
                            'description': f'ID {msg_id} 短时间内重复报文: 间隔 {timestamp-last_time:.3f}s',
                            'severity': 'WARNING',
                            'interval': timestamp - last_time
                        }
                        problem_messages.append(problem)
                        msg['is_problem'] = True
                        msg['problem_type'] = 'DUPLICATE_MESSAGE'
                
                recent_messages[key] = timestamp
                
        except Exception as e:
            print(f"[ERROR] 分析问题报文时出错: {e}")
            import traceback
            traceback.print_exc()
        
        return problem_messages
            
    def _post_process_results(self, results):
        """后处理分析结果"""
        print(f"[DEBUG] _post_process_results: 输入结果消息数量 = {len(results.get('messages', []))}")
        print(f"[DEBUG] _post_process_results: 输入结果类型 = {type(results)}")
        print(f"[DEBUG] _post_process_results: 输入结果包含的键 = {results.keys() if isinstance(results, dict) else 'N/A'}")
        
        # 确保 results 是字典
        if not isinstance(results, dict):
            print(f"[WARNING] 结果不是字典类型: {type(results)}")
            results = {'messages': [], 'errors': [], 'statistics': {}, 'stats': {}}
        
        # 获取消息列表
        messages = results.get('messages', [])
        
        if not messages:
            print(f"[WARNING] 后处理: 没有消息数据!")
            # 确保至少有空列表
            if 'messages' not in results:
                results['messages'] = []
            return results
        
        print(f"[DEBUG] 后处理: 处理 {len(messages)} 条消息")
        
        # 分析问题报文
        problem_messages = self._analyze_problem_messages(messages)
        
        # 更新统计信息
        stats = results.get('stats', {})
        if not stats:
            stats = {}
        
        # 基本统计
        stats['total_messages'] = len(messages)
        stats['problem_message_count'] = len(problem_messages)
        if messages:
            stats['problem_message_rate'] = (len(problem_messages) / len(messages)) * 100
        else:
            stats['problem_message_rate'] = 0
        
        # 统计唯一ID
        unique_ids = set()
        for msg in messages:
            msg_id = msg.get('id')
            if msg_id is not None:
                unique_ids.add(msg_id)
        stats['unique_ids'] = len(unique_ids)
        
        # 统计周期（如果有）
        periods = []
        for msg in messages:
            period = msg.get('period')
            if period is not None and isinstance(period, (int, float)):
                periods.append(period)
        
        if periods:
            stats['avg_period'] = sum(periods) / len(periods) * 1000  # 转换为毫秒
            stats['max_period'] = max(periods) * 1000
            stats['min_period'] = min(periods) * 1000
        else:
            stats['avg_period'] = 0
            stats['max_period'] = 0
            stats['min_period'] = 0
        
        # 将问题报文信息添加到结果中
        if problem_messages:
            results['problem_messages'] = problem_messages
        
        # 确保统计信息存在
        if 'statistics' not in results:
            results['statistics'] = {}
        
        # 复制到 statistics
        results['statistics'].update(stats)
        results['stats'] = stats
        
        print(f"[DEBUG] _post_process_results: 输出结果消息数量 = {len(results.get('messages', []))}")
        print(f"[DEBUG] _post_process_results: 问题报文数量 = {len(problem_messages)}")
        print(f"[DEBUG] _post_process_results: 统计信息 = {stats}")
        
        return results
            
    def stop(self):
        """安全停止分析线程"""
        self._is_running = False
        self.wait(5000)  # 等待5秒
        if self.isRunning():
            self.terminate()
            
    def _parse_csv_file(self, file_path):
        """解析特殊格式的CSV文件"""
        import pandas as pd
        from datetime import datetime
        import re
        
        messages = []
        
        try:
            # 读取CSV文件
            df = pd.read_csv(file_path)
            
            # 打印调试信息
            print(f"[DEBUG] CSV列名: {df.columns.tolist()}")
            print(f"[DEBUG] 前几行数据:")
            print(df.head())
            print(f"[DEBUG] 数据形状: {df.shape}")
            
            # 检查DataFrame是否有足够的列
            if df.shape[1] < 5:
                print(f"[ERROR] CSV文件列数不足，期望至少5列，实际{df.shape[1]}列")
                return messages
            
            # 解析每行数据
            for idx, row in df.iterrows():
                try:
                    # 调试：打印当前行数据
                    print(f"[DEBUG] 解析第{idx}行: {row.tolist()}")
                    
                    # 解析时间戳 - 从第一列
                    # 你的CSV格式: 08-20-10:17:15.80586,797,Tx,,02 10 03 00 00 00 00 00
                    timestamp_str = str(row.iloc[0]) if len(row) > 0 else ''
                    
                    # 获取ID - 从第二列
                    id_str = str(row.iloc[1]) if len(row) > 1 else ''
                    
                    # 解析方向 - 从第三列
                    direction = str(row.iloc[2]) if len(row) > 2 else ''
                    
                    # 跳过第4列（可能是空列）
                    # 解析数据字段 - 从第五列
                    data_hex = str(row.iloc[4]) if len(row) > 4 else ''
                    
                    # 解析时间戳（传递当前行索引）
                    timestamp = self._parse_csv_timestamp(timestamp_str, idx)
                    
                    # 解析ID
                    id_value = 0
                    if id_str and id_str.lower() != 'na' and id_str.strip() != '':
                        # 清理ID字符串
                        id_str_clean = id_str.strip()
                        
                        # 尝试解析为十进制或十六进制
                        try:
                            # 如果是十六进制格式
                            if '0x' in id_str_clean.lower():
                                id_value = int(id_str_clean, 16)
                            elif re.match(r'^[0-9A-Fa-f]+$', id_str_clean):
                                id_value = int(id_str_clean, 16)
                            else:
                                # 尝试十进制
                                id_value = int(id_str_clean)
                        except ValueError as ve:
                            print(f"[WARNING] 第{idx}行: 无法解析ID '{id_str}' - {ve}")
                            # 尝试从字符串中提取数字
                            match = re.search(r'\d+', id_str_clean)
                            if match:
                                try:
                                    id_value = int(match.group())
                                except:
                                    id_value = idx  # 使用行索引作为ID
                    else:
                        print(f"[DEBUG] 第{idx}行: 空ID字符串")
                        id_value = idx  # 使用行索引作为ID
                    
                    # 解析数据长度
                    data_bytes = data_hex.replace(' ', '')
                    actual_dlc = len(data_bytes) // 2
                    
                    # 创建消息对象
                    message = {
                        'index': idx,
                        'timestamp': timestamp,
                        'original_timestamp': timestamp_str,
                        'Frame_type':'',
                        'direction': 'TX' if direction.upper() in ['TX', 'T', 'TRANSMIT'] else 'RX',
                        'id': id_value,
                        'dlc': actual_dlc,
                        'length': actual_dlc,
                        'data_hex': data_hex,
                        'data': data_hex,
                        'channel': '',
                        'type': 'CAN',
                        'is_error': False,
                        'is_warning': False,
                        'is_problem': False,
                        'note': f"原始ID字符串: {id_str}",
                        'raw_row': row.to_dict() if hasattr(row, 'to_dict') else {}
                    }
                    
                    messages.append(message)
                    
                    # 打印成功消息
                    print(f"[DEBUG] 第{idx}行解析成功: ID={id_value}, 方向={message['direction']}, 数据={data_hex}")
                    
                except Exception as e:
                    print(f"[ERROR] 解析CSV行 {idx} 时出错: {e}")
                    import traceback
                    traceback.print_exc()
                    continue
            
            print(f"[INFO] CSV解析完成，共 {len(messages)} 条消息")
            
            # 计算周期
            if messages:
                for i in range(1, len(messages)):
                    try:
                        if messages[i]['timestamp'] and messages[i-1]['timestamp']:
                            messages[i]['period'] = messages[i]['timestamp'] - messages[i-1]['timestamp']
                        else:
                            messages[i]['period'] = 0
                    except:
                        messages[i]['period'] = 0
            
            return messages
            
        except Exception as e:
            print(f"[ERROR] 解析CSV文件失败: {e}")
            import traceback
            traceback.print_exc()
            return []
                        
    def _parse_csv_timestamp(self, timestamp_str, row_index=0):
        """解析CSV文件中的自定义时间戳格式"""
        try:
            if not timestamp_str or timestamp_str == '' or pd.isna(timestamp_str):
                # 返回相对时间（基于行索引）
                return float(row_index) * 0.001
                
            timestamp_str = str(timestamp_str).strip()
            
            # 如果包含逗号，取第一部分
            if ',' in timestamp_str:
                parts = timestamp_str.split(',')
                timestamp_str = parts[0].strip()
            
            # 尝试解析格式: 08-20-10:17:15.80586
            # 这种格式看起来像是: 月-日-时:分:秒.微秒
            
            # 首先检查是否是标准格式
            import re
            
            # 尝试多种模式
            patterns = [
                # 模式1: 08-20-10:17:15.80586
                r'(\d{2})-(\d{2})-(\d{2}):(\d{2}):(\d{2})\.(\d+)',
                # 模式2: 08-20-10:17:15
                r'(\d{2})-(\d{2})-(\d{2}):(\d{2}):(\d{2})',
                # 模式3: 月-日 时:分:秒.微秒
                r'(\d{2})-(\d{2})\s+(\d{2}):(\d{2}):(\d{2})\.(\d+)',
            ]
            
            for pattern in patterns:
                match = re.match(pattern, timestamp_str)
                if match:
                    groups = match.groups()
                    
                    if len(groups) >= 5:
                        month = int(groups[0])
                        day = int(groups[1])
                        hour = int(groups[2])
                        minute = int(groups[3])
                        second = int(groups[4])
                        
                        # 处理微秒
                        microsecond = 0
                        if len(groups) >= 6:
                            microsecond_str = groups[5]
                            microsecond = int(microsecond_str.ljust(6, '0')[:6])
                        
                        # 创建datetime对象
                        from datetime import datetime
                        current_year = datetime.now().year
                        
                        dt = datetime(
                            year=current_year,
                            month=month,
                            day=day,
                            hour=hour,
                            minute=minute,
                            second=second,
                            microsecond=microsecond
                        )
                        
                        return dt.timestamp()
            
            # 如果都不匹配，返回相对时间
            print(f"[DEBUG] 时间戳格式不匹配: '{timestamp_str}'，使用相对时间")
            return float(row_index) * 0.001
            
        except Exception as e:
            print(f"[WARNING] 解析时间戳 '{timestamp_str}' 失败: {e}")
            return float(row_index) * 0.001  # 返回基于行索引的相对时间


    def _parse_custom_timestamp(self, timestamp_str):
        """解析自定义时间戳格式: 08-20-10:17:15.80586"""
        try:
            # 格式: 月-日-时:分:秒.微秒
            if not timestamp_str or pd.isna(timestamp_str):
                return 0
                
            # 移除可能的空白字符
            timestamp_str = str(timestamp_str).strip()
            
            # 处理格式: "08-20-10:17:15.80586"
            if '-' in timestamp_str and ':' in timestamp_str:
                try:
                    # 分割月-日和时分秒
                    date_part, time_part = timestamp_str.split('-', 1)
                    month = int(date_part)
                    
                    # 进一步分割日-时
                    if '-' in time_part:
                        day_part, rest = time_part.split('-', 1)
                        day = int(day_part)
                        time_str = rest
                    else:
                        # 如果没有第二个-，尝试直接解析
                        parts = time_part.split(':')
                        if len(parts) >= 3:
                            day = int(parts[0])
                            hour = int(parts[1])
                            minute = int(parts[2])
                            
                            # 处理秒和微秒
                            if '.' in parts[2]:
                                second_part = parts[2].split('.')
                                second = int(second_part[0])
                                microsecond = int(second_part[1].ljust(6, '0')[:6])
                            else:
                                second = int(parts[2])
                                microsecond = 0
                                
                            # 获取当前年份
                            from datetime import datetime
                            current_year = datetime.now().year
                            
                            # 创建datetime对象
                            dt = datetime(
                                year=current_year,
                                month=month,
                                day=day,
                                hour=hour,
                                minute=minute,
                                second=second,
                                microsecond=microsecond
                            )
                            
                            return dt.timestamp()
                except Exception as e:
                    print(f"[WARNING] 解析时间戳 '{timestamp_str}' 失败: {e}")
                    
            # 如果无法解析，返回索引作为相对时间
            return 0
            
        except Exception as e:
            print(f"[ERROR] 时间戳解析异常: {e}")
            return 0

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CAN/UDS报文智能分析系统")
        self.setGeometry(100, 100, 1400, 900)
        
        self.current_file = None
        self.analysis_results = {}
        
        self.init_ui()
        self.create_connections()
        
    def init_ui(self):
        # 创建中心部件
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        
        # 顶部工具栏
        self.create_toolbar()
        
        # 主分割器
        splitter = QSplitter(Qt.Horizontal)
        
        # 左侧：文件树和错误列表
        left_widget = QWidget()
        left_layout = QVBoxLayout(left_widget)
        
        # 文件树
        self.file_tree = QTreeWidget()
        self.file_tree.setHeaderLabels(["名称", "类型", "时间", "状态"])
        self.file_tree.setMinimumWidth(300)
        left_layout.addWidget(QLabel("加载的文件:"))
        left_layout.addWidget(self.file_tree)
        
        # 错误列表
        self.error_tree = QTreeWidget()
        self.error_tree.setHeaderLabels(["ID", "类型", "描述", "严重程度"])
        left_layout.addWidget(QLabel("检测到的错误:"))
        left_layout.addWidget(self.error_tree)
        
        splitter.addWidget(left_widget)
        
        # 右侧：Tab页面
        self.tab_widget = QTabWidget()
        
        # Tab 1: 报文详情
        self.message_tab = QWidget()
        self.setup_message_tab()
        self.tab_widget.addTab(self.message_tab, "报文详情")
        
        # Tab 2: 统计分析
        self.stats_tab = QWidget()
        self.setup_stats_tab()
        self.tab_widget.addTab(self.stats_tab, "统计分析")
        
        # Tab 3: 时序图
        self.plot_tab = QWidget()
        self.setup_plot_tab()
        self.tab_widget.addTab(self.plot_tab, "时序分析")
        
        # Tab 4: AI分析
        self.ai_tab = QWidget()
        self.setup_ai_tab()
        self.tab_widget.addTab(self.ai_tab, "智能诊断")
        
        splitter.addWidget(self.tab_widget)
        splitter.setSizes([400, 1000])
        
        main_layout.addWidget(splitter)
        
        # 底部状态栏
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("就绪")
        
        # 进度标签
        self.progress_label = QLabel("")
        self.status_bar.addPermanentWidget(self.progress_label)
        
    def setup_stats_tab(self):
        layout = QVBoxLayout(self.stats_tab)
        
        # 统计信息
        stats_layout = QHBoxLayout()
        
        # 左侧统计面板
        left_stats = QVBoxLayout()
        self.total_messages_label = QLabel("总报文数: 0")
        self.error_messages_label = QLabel("错误报文数: 0")
        self.unique_ids_label = QLabel("唯一ID数: 0")
        self.avg_period_label = QLabel("平均周期: 0ms")
        self.problem_messages_label = QLabel("问题报文: 0 (0%)")
        self.problem_messages_label.setStyleSheet("color: #8B008B; font-weight: bold;")
        
        left_stats.addWidget(self.total_messages_label)
        left_stats.addWidget(self.error_messages_label)
        left_stats.addWidget(self.unique_ids_label)
        left_stats.addWidget(self.avg_period_label)
        left_stats.addWidget(self.problem_messages_label)
        left_stats.addStretch()
        
        # 右侧错误分布
        right_stats = QVBoxLayout()
        self.error_distribution_table = QTableWidget()
        self.error_distribution_table.setColumnCount(3)
        self.error_distribution_table.setHorizontalHeaderLabels([
            "错误类型", "数量", "百分比"
        ])
        right_stats.addWidget(QLabel("错误类型分布:"))
        right_stats.addWidget(self.error_distribution_table)
        
        stats_layout.addLayout(left_stats)
        stats_layout.addLayout(right_stats)
        stats_layout.setStretch(0, 1)
        stats_layout.setStretch(1, 2)
        
        layout.addLayout(stats_layout)
        
        # 详细信息 - 使用QTextEdit并添加滚动条
        layout.addWidget(QLabel("详细统计:"))
        self.stats_details = QTextEdit()
        self.stats_details.setReadOnly(True)
        self.stats_details.setMaximumHeight(300)
        self.stats_details.setStyleSheet("""
            QTextEdit {
                font-family: "Courier New", monospace;
                font-size: 10pt;
                background-color: #f8f9fa;
                border: 1px solid #ddd;
                border-radius: 5px;
                padding: 10px;
            }
        """)
        layout.addWidget(self.stats_details)
        
    def setup_plot_tab(self):
        layout = QVBoxLayout(self.plot_tab)
        
        # 绘图控制
        control_layout = QHBoxLayout()
        control_layout.addWidget(QLabel("选择ID:"))
        self.id_selector = QTextEdit()
        self.id_selector.setMaximumHeight(30)
        control_layout.addWidget(self.id_selector)
        
        self.plot_btn = QPushButton("生成时序图")
        control_layout.addWidget(self.plot_btn)
        control_layout.addStretch()
        
        layout.addLayout(control_layout)
        
        # Matplotlib图形
        self.figure, self.ax = plt.subplots(figsize=(10, 6))
        self.canvas = FigureCanvas(self.figure)
        layout.addWidget(self.canvas)
        
    def setup_ai_tab(self):
        layout = QVBoxLayout(self.ai_tab)
        
        # AI分析结果
        self.ai_result_text = QTextEdit()
        self.ai_result_text.setReadOnly(True)
        self.ai_result_text.setFont(QFont("Consolas", 10))
        
        # AI建议
        self.ai_suggestions = QTextEdit()
        self.ai_suggestions.setReadOnly(True)
        
        # 分析按钮
        self.ai_analyze_btn = QPushButton("运行AI深度分析")
        self.ai_analyze_btn.setStyleSheet("""
            QPushButton {
                background-color: #4CAF50;
                color: white;
                font-weight: bold;
                padding: 10px;
                font-size: 14px;
            }
            QPushButton:hover {
                background-color: #45a049;
            }
        """)
        
        layout.addWidget(QLabel("AI分析报告:"))
        layout.addWidget(self.ai_result_text)
        layout.addWidget(QLabel("智能建议:"))
        layout.addWidget(self.ai_suggestions)
        layout.addWidget(self.ai_analyze_btn)
        
    def create_toolbar(self):
        toolbar = self.addToolBar("主工具栏")
        
        # 文件操作
        open_action = QAction("打开文件", self)
        open_action.triggered.connect(self.open_file)
        toolbar.addAction(open_action)
        
        toolbar.addSeparator()
        
        # 分析操作
        analyze_action = QAction("开始分析", self)
        analyze_action.triggered.connect(self.start_analysis)
        toolbar.addAction(analyze_action)
        
        export_action = QAction("导出报告", self)
        export_action.triggered.connect(self.export_report)
        toolbar.addAction(export_action)
        
        toolbar.addSeparator()
        
        # 工具
        compare_action = QAction("对比分析", self)
        compare_action.triggered.connect(self.compare_files)
        toolbar.addAction(compare_action)
        
    def create_connections(self):
        # 连接信号槽
        #self.search_btn.clicked.connect(self.search_messages)
        self.plot_btn.clicked.connect(self.plot_timing)
        self.ai_analyze_btn.clicked.connect(self.run_ai_analysis)
        
        # 表格双击事件
        self.message_table.doubleClicked.connect(self.on_message_double_click)
        self.error_tree.doubleClicked.connect(self.on_error_double_click)
        
        #文件树选择事件
        self.file_tree.itemClicked.connect(self.on_file_item_clicked)
        self.file_tree.itemClicked.connect(self.on_file_item_double_clicked)
        # 添加防重复点击保护
        self.last_click_time = 0
        self.click_delay = 300  # 300毫秒内不响应第二次点击
        
    def open_file(self):
        """打开文件"""
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "选择CAN/UDS日志文件",
            "",
            "日志文件 (*.log *.asc *.blf *.csv *.txt);;所有文件 (*.*)"
        )
        
        if file_path:
            self.current_file = file_path
            self.status_bar.showMessage(f"已加载: {file_path}")
            
            # 添加到文件树
            item = QTreeWidgetItem(self.file_tree)
            item.setText(0, file_path.split("/")[-1])
            item.setText(1, "CAN Log")
            item.setText(2, datetime.now().strftime("%H:%M:%S"))
            item.setText(3, "待分析")
            
            item.setData(0, Qt.UserRole, file_path)
            
            self.file_tree.addTopLevelItem(item)
            
    def start_analysis(self):
        """开始分析"""
        # 检查当前选中的文件树项目
        current_item = self.file_tree.currentItem()
        
        if current_item:
            # 尝试从选中的项目获取文件路径
            file_path = current_item.data(0, Qt.UserRole)
            if file_path and os.path.exists(file_path):
                self.current_file = file_path
                print(f"[DEBUG] 从文件树选择文件: {self.current_file}")
            else:
                # 如果用户数据中没有，检查是否已有当前文件
                if not self.current_file:
                    QMessageBox.warning(self, "警告", "请先打开有效的日志文件")
                    return
        else:
            # 如果没有选中的项目，检查是否已有当前文件
            if not self.current_file:
                QMessageBox.warning(self, "警告", "请先打开日志文件")
                return
            
        print(f"[DEBUG] 开始分析文件: {self.current_file}")
        
        # 禁用工具栏上的分析按钮
        toolbar = self.findChild(QToolBar)
        if toolbar:
            for action in toolbar.actions():
                if action.text() == "开始分析":
                    action.setEnabled(False)
                    self.current_analyze_action = action  # 保存引用
                    break
        
        self.status_bar.showMessage("正在分析...")
        self.progress_label.setText("分析中...")
        
        # 显示进度对话框
        self.progress_dialog = QProgressDialog("正在分析文件...", "取消", 0, 100, self)
        self.progress_dialog.setWindowTitle("分析进度")
        self.progress_dialog.setWindowModality(Qt.WindowModal)
        self.progress_dialog.setMinimumDuration(0)
        self.progress_dialog.show()
        
        # 根据文件类型选择分析器
        file_ext = self.current_file.split('.')[-1].lower()
        parser_type = "CAN"
        
        # 判断是否为UDS日志（根据文件内容或扩展名）
        if self._is_uds_log(self.current_file):
            parser_type = "UDS"
            print(f"[DEBUG] 检测为UDS日志，使用UDS分析器")
        else:
            print(f"[DEBUG] 检测为CAN日志，使用CAN分析器")
        
        # 创建分析线程
        print(f"[DEBUG] 创建分析线程...")
        self.analysis_thread = AnalysisThread(self.current_file, parser_type)
        self.analysis_thread.analysis_completed.connect(self.on_analysis_completed)
        self.analysis_thread.progress_updated.connect(self.update_progress)
        self.analysis_thread.finished.connect(self.on_analysis_finished)
        
        # 连接取消按钮
        self.progress_dialog.canceled.connect(self.cancel_analysis)
        
        # 启动线程
        print(f"[DEBUG] 启动分析线程")
        self.analysis_thread.start()

    def on_file_item_clicked(self, item, column):
        """文件树点击事件"""
        if item:
            # 从用户数据中获取文件路径
            file_path = item.data(0, Qt.UserRole)
            if file_path:
                self.current_file = file_path
                self.status_bar.showMessage(f"已选中: {file_path}")
                print(f"[DEBUG] 点击文件树项目，设置当前文件为: {file_path}")
                
                # 更新选中项目状态
                for i in range(self.file_tree.topLevelItemCount()):
                    top_item = self.file_tree.topLevelItem(i)
                    if top_item == item:
                        # 可以在这里高亮显示选中的项目
                        pass
            
    def on_file_item_double_clicked(self, item, column):
        """文件树双击事件 - 直接分析选中的文件"""
        if item:
            # 从用户数据中获取文件路径
            file_path = item.data(0, Qt.UserRole)
            if file_path and os.path.exists(file_path):
                self.current_file = file_path
                print(f"[DEBUG] 双击文件树项目，开始分析: {file_path}")
                self.start_analysis()
            else:
                QMessageBox.warning(self, "警告", "无法获取有效的文件路径")
                
    def _is_uds_log(self, file_path):
        """判断是否为UDS日志文件"""
        try:
            # 方法1：根据文件扩展名判断
            file_ext = file_path.lower().split('.')[-1]
            
            if file_ext in ['uds', 'diag', 'diagnostic']:
                return True
                
            # 方法2：根据文件内容判断（读取前几行）
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                first_lines = [f.readline().strip() for _ in range(10)]
            
            # 如果是CSV格式，检查是否包含UDS服务码
            if file_ext == 'csv':
                for line in first_lines:
                    # 检查数据字段是否包含UDS服务码
                    if 'Data' in line or any(uds_service in line for uds_service in ['10', '22', '27', '2E', '19', '31', '3E']):
                        return True
            
            # 方法3：根据文件名关键词
            file_name = file_path.lower()
            if 'uds' in file_name or 'diag' in file_name or 'diagnostic' in file_name:
                return True
                
        except Exception as e:
            print(f"[DEBUG] 判断UDS日志时出错: {e}")
            pass
            
        return False
    
    def update_progress(self, value):
        """更新进度"""
        self.progress_label.setText(f"进度: {value}%")
        if hasattr(self, 'progress_dialog'):
            self.progress_dialog.setValue(value)
            
    def cancel_analysis(self):
        """取消分析"""
        if hasattr(self, 'analysis_thread') and self.analysis_thread.isRunning():
            self.analysis_thread.terminate()
            self.analysis_thread.wait()
            self.status_bar.showMessage("分析已取消")
            self.progress_label.setText("已取消")
            
        if hasattr(self, 'progress_dialog'):
            self.progress_dialog.close()

    def on_analysis_finished(self):
        """分析线程完成"""
        # 重新启用分析按钮
        if hasattr(self, 'analyze_btn'):
            self.analyze_btn.setEnabled(True)
            
        # 关闭进度对话框
        if hasattr(self, 'progress_dialog'):
            self.progress_dialog.close()
            
        self.progress_label.setText("就绪")

    def update_file_tree_status(self, file_path, status="分析完成", color=None):
        """更新文件树中对应文件的状态"""
        for i in range(self.file_tree.topLevelItemCount()):
            item = self.file_tree.topLevelItem(i)
            stored_path = item.data(0, Qt.UserRole)
            if stored_path == file_path:
                item.setText(3, status)
                if color:
                    item.setForeground(3, color)
                break
             
    def update_message_table(self, messages):
        """更新报文表格"""
        # 清空表格
        self.message_table.setRowCount(0)
        
        if not messages:
            return
            
        # 设置表格行数
        self.message_table.setRowCount(len(messages))
        
        # 存储所有消息供过滤使用
        self.all_messages = messages  # 保存所有消息
        
        for i, msg in enumerate(messages):
            # 获取原始时间戳字符串
            original_ts = msg.get('original_timestamp', '')
            
            # 获取计算的时间戳
            calculated_ts = msg.get('timestamp', 0)
            
            # 组合显示
            if original_ts:
                # 显示原始时间戳
                timestamp_str = f"{original_ts}"
                # 添加工具提示显示计算的时间戳
                timestamp_tooltip = f"原始: {original_ts}\n计算: {calculated_ts:.6f}"
            else:
                timestamp_str = f"{calculated_ts:.6f}"
                timestamp_tooltip = f"计算时间戳: {calculated_ts:.6f}"
            
            #获取报文帧类型
            
            FrameType = msg.get('Frame_type','')
            
            # 获取ID并格式化为十六进制
            msg_id = msg.get('id', 0)
            if isinstance(msg_id, (int, float)):
                id_str = f"0x{int(msg_id):03X}"
            else:
                id_str = str(msg_id)
            
            # 获取方向
            direction = msg.get('direction', '')
            
            # 获取数据长度
            length = msg.get('length', msg.get('dlc', 0))
            
            # 获取数据
            data_hex = msg.get('data_hex', msg.get('data', ''))
            
            # 获取周期（如果有）
            period = msg.get('period', 0)
            if isinstance(period, (int, float)):
                period_str = f"{period*1000:.2f}"  # 转换为毫秒
            else:
                period_str = str(period)
            
            # 确定状态和备注
            status = ""
            note = ""
            
            # 检查是否是有问题的报文
            if msg.get('is_problem', False):
                problem_type = msg.get('problem_type', '')
                if problem_type == 'TIMING_ANOMALY':
                    status = "时间异常"
                    interval = msg.get('interval', 0)
                    avg_interval = msg.get('avg_interval', 0)
                    ratio = msg.get('ratio', 0)
                    note = f"间隔{interval:.3f}s,平均{avg_interval:.3f}s,比率{ratio:.1f}倍"
                elif problem_type == 'LENGTH_MISMATCH':
                    status = "长度不匹配"
                    expected = msg.get('expected_length', 0)
                    actual = msg.get('actual_length', 0)
                    note = f"期望{expected},实际{actual}"
                elif problem_type == 'DUPLICATE_MESSAGE':
                    status = "重复报文"
                    interval = msg.get('interval', 0)
                    note = f"重复间隔{interval:.3f}s"
            elif msg.get('is_error', False):
                status = "错误"
                note = msg.get('note', '')
            elif msg.get('is_warning', False):
                status = "警告"
                note = msg.get('note', '')
            else:
                status = "正常"
            
            # 设置行数据
            items = [
                QTableWidgetItem(timestamp_str),
                QTableWidgetItem(FrameType),
                QTableWidgetItem(id_str),
                QTableWidgetItem(direction),
                QTableWidgetItem(str(length)),
                QTableWidgetItem(data_hex),
                QTableWidgetItem(period_str),
                QTableWidgetItem(status),
                QTableWidgetItem(note)
            ]
            
            # 为时间戳列添加工具提示
            items[0].setToolTip(timestamp_tooltip)
            
            # 根据状态设置颜色
            color = None
            if msg.get('is_error', False):
                color = QColor(255, 200, 200)  # 浅红色背景
            elif msg.get('is_warning', False):
                color = QColor(255, 255, 200)  # 浅黄色背景
            elif msg.get('is_problem', False):
                problem_type = msg.get('problem_type', '')
                if problem_type == 'TIMING_ANOMALY':
                    color = QColor(255, 220, 220)  # 浅粉色
                elif problem_type == 'LENGTH_MISMATCH':
                    color = QColor(255, 240, 200)  # 浅橙色
                elif problem_type == 'DUPLICATE_MESSAGE':
                    color = QColor(220, 240, 255)  # 浅蓝色
            
            # 应用颜色
            for j, item in enumerate(items):
                if color:
                    item.setBackground(color)
                # 设置字体颜色
                if msg.get('is_error', False):
                    item.setForeground(Qt.red)
                elif msg.get('is_warning', False):
                    item.setForeground(QColor(255, 140, 0))  # 橙色
                elif msg.get('is_problem', False):
                    item.setForeground(QColor(138, 43, 226))  # 紫色
                
                # 设置文本对齐
                if j == 0:  # 时间戳列左对齐（便于阅读原始格式）
                    item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                else:
                    item.setTextAlignment(Qt.AlignCenter)
                
                # 添加到表格
                self.message_table.setItem(i, j, item)
            
            # 为问题报文添加工具提示
            if msg.get('is_problem', False):
                tooltip = self._get_problem_tooltip(msg)
                for j in range(len(items)):
                    self.message_table.item(i, j).setToolTip(tooltip)
        
        # 自动调整列宽
        self.message_table.resizeColumnsToContents()
        
        # 显示行号
        for i in range(len(messages)):
            self.message_table.setVerticalHeaderItem(i, QTableWidgetItem(str(i)))
            
    def update_error_tree(self, errors):
        """更新错误树"""
        self.error_tree.clear()
        
        for error in errors[0]:
            item = QTreeWidgetItem(self.error_tree)
            item.setText(0, f"0x{error.get('id', 0):03X}")
            item.setText(1, error.get("type", ""))
            item.setText(2, error.get("description", ""))
            item.setText(3, error.get("severity", ""))
            
            # 根据严重程度设置颜色
            severity = error.get("severity", "").lower()
            if "critical" in severity:
                item.setForeground(0, Qt.red)
            elif "warning" in severity:
                item.setForeground(0, QColor(255, 165, 0))
            elif "info" in severity:
                item.setForeground(0, Qt.blue)
                
    def update_statistics(self, stats):
        """更新统计信息"""
        self.total_messages_label.setText(f"总报文数: {stats.get('total_messages', 0)}")
        self.error_messages_label.setText(f"错误报文数: {stats.get('error_messages', 0)}")
        self.unique_ids_label.setText(f"唯一ID数: {stats.get('unique_ids', 0)}")
        self.avg_period_label.setText(f"平均周期: {stats.get('avg_period', 0):.2f}ms")
        
        # 如果有问题报文统计，添加显示
        if 'problem_message_count' in stats:
            problem_count = stats.get('problem_message_count', 0)
            problem_rate = stats.get('problem_message_rate', 0)
            
            # 在统计标签中显示问题报文信息
            self.problem_messages_label = QLabel(f"问题报文: {problem_count} ({problem_rate:.2f}%)")
            self.problem_messages_label.setStyleSheet("color: #8B008B; font-weight: bold;")
            
            # 如果没有添加过这个标签，就添加到布局中
            if not hasattr(self, 'problem_messages_label_added'):
                left_stats = self.findChild(QVBoxLayout)
                if left_stats:
                    left_stats.insertWidget(4, self.problem_messages_label)
                    self.problem_messages_label_added = True
        
        # 更新错误分布
        error_dist = stats.get("error_distribution", {})
        self.error_distribution_table.setRowCount(len(error_dist))
        
        for i, (error_type, count) in enumerate(error_dist.items()):
            percentage = (count / max(stats.get('total_messages', 1), 1)) * 100
            
            self.error_distribution_table.setItem(i, 0, QTableWidgetItem(error_type))
            self.error_distribution_table.setItem(i, 1, QTableWidgetItem(str(count)))
            self.error_distribution_table.setItem(i, 2, 
                QTableWidgetItem(f"{percentage:.2f}%"))
        
        # 更新详细统计信息
        self._update_detailed_statistics(stats)
                
    def update_ai_analysis(self, results):
        """更新AI分析结果"""
        ai_report = self.generate_ai_report(results)
        self.ai_result_text.setPlainText(ai_report)
        
        suggestions = self.generate_suggestions(results)
        self.ai_suggestions.setPlainText(suggestions)
        
    def generate_ai_report(self, results):
        """生成AI分析报告"""
        report = "=" * 60 + "\n"
        report += "        AI智能分析报告\n"
        report += "=" * 60 + "\n\n"
        
        stats = results.get("statistics", {})
        errors = results.get("errors", [])
        problem_messages = results.get("problem_messages", [])
        
        # 总体评估
        error_count = len(errors)
        problem_count = len(problem_messages)
        total_messages = stats.get("total_messages", 1)
        error_ratio = (error_count / total_messages) * 100
        problem_ratio = (problem_count / total_messages) * 100
        
        report += "1. 总体评估:\n"
        report += f"   - 总报文数: {total_messages}\n"
        report += f"   - 错误数: {error_count}\n"
        report += f"   - 问题报文数: {problem_count}\n"
        report += f"   - 问题率: {problem_ratio:.2f}%\n"
        
        if error_ratio < 1 and problem_ratio < 5:
            report += "   - 状态: ✅ 优秀 (错误率<1%, 问题率<5%)\n"
        elif error_ratio < 5 and problem_ratio < 10:
            report += "   - 状态: ⚠️  良好\n"
        else:
            report += "   - 状态: ❌ 需要关注\n"
            
        # 问题报文分析
        if problem_messages:
            report += "\n2. 问题报文分析:\n"
            
            # 按问题类型分组
            problem_types = {}
            for problem in problem_messages:
                ptype = problem.get('type', 'Unknown')
                problem_types[ptype] = problem_types.get(ptype, 0) + 1
            
            for ptype, count in problem_types.items():
                percentage = (count / max(problem_count, 1)) * 100
                report += f"   - {ptype}: {count}次 ({percentage:.1f}%)\n"
            
            # 最频繁的问题ID
            problem_ids = {}
            for problem in problem_messages:
                msg_id = problem.get('id', 'unknown')
                problem_ids[msg_id] = problem_ids.get(msg_id, 0) + 1
            
            if problem_ids:
                report += "\n3. 问题最频繁的ID:\n"
                sorted_ids = sorted(problem_ids.items(), key=lambda x: x[1], reverse=True)[:5]
                for msg_id, count in sorted_ids:
                    percentage = (count / problem_count) * 100
                    report += f"   - ID {msg_id}: {count}次 ({percentage:.1f}%)\n"
        
        return report
        
    def generate_suggestions(self, results):
        """生成智能建议"""
        errors = results.get("errors", [])
        problem_messages = results.get("problem_messages", [])
        
        if not errors and not problem_messages:
            return "✅ 未检测到错误和问题报文。网络通信状态良好。"
            
        suggestions = "🤖 智能建议:\n\n"
        
        # 分析问题报文类型
        problem_types = [p.get('type', '') for p in problem_messages]
        
        if "TIMING_ANOMALY" in problem_types:
            suggestions += "⏰ 检测到时序异常报文:\n"
            suggestions += "   - 检查网络负载是否过高\n"
            suggestions += "   - 验证ECU的定时器配置\n"
            suggestions += "   - 检查是否有硬件中断影响\n\n"
            
        if "LENGTH_MISMATCH" in problem_types:
            suggestions += "📏 检测到长度不匹配报文:\n"
            suggestions += "   - 检查DBC文件配置\n"
            suggestions += "   - 验证发送端的数据打包逻辑\n"
            suggestions += "   - 检查接收端的解析逻辑\n\n"
            
        if "DUPLICATE_MESSAGE" in problem_types:
            suggestions += "🔄 检测到重复报文:\n"
            suggestions += "   - 检查发送逻辑是否有重复发送\n"
            suggestions += "   - 验证是否有多个节点发送相同ID\n"
            suggestions += "   - 检查ACK机制是否正常工作\n\n"
        
        suggestions += "📋 推荐排查步骤:\n"
        suggestions += "1. 优先解决严重错误 (Critical)\n"
        suggestions += "2. 检查最频繁的问题ID\n"
        suggestions += "3. 分析问题报文的时间分布\n"
        suggestions += "4. 验证通信矩阵配置\n"
        suggestions += "5. 如有必要，更新固件版本\n"
        
        return suggestions
        
    def search_messages(self):
        """搜索报文"""
        search_text = self.search_input.toPlainText().strip().lower()
        if not search_text:
            return
            
        for row in range(self.message_table.rowCount()):
            found = False
            for col in range(self.message_table.columnCount()):
                item = self.message_table.item(row, col)
                if item and search_text in item.text().lower():
                    found = True
                    break
                    
            # 隐藏未找到的行
            self.message_table.setRowHidden(row, not found)
            
    def plot_timing(self):
        """绘制时序图"""
        if not self.analysis_results:
            return
            
        # 清空图形
        self.ax.clear()
        
        # 获取数据
        messages = self.analysis_results.get("messages", [])
        
        # 按ID分组
        id_data = {}
        for msg in messages:
            msg_id = msg.get("id")
            timestamp = msg.get("timestamp", 0)
            if msg_id not in id_data:
                id_data[msg_id] = []
            id_data[msg_id].append(timestamp)
            
        # 绘制时序图
        for i, (msg_id, timestamps) in enumerate(id_data.items()):
            if timestamps:
                # 计算时间间隔
                intervals = np.diff(sorted(timestamps))
                self.ax.plot(range(len(intervals)), intervals, 
                           label=f"0x{msg_id:03X}", marker='o', markersize=3)
                
        self.ax.set_xlabel("报文序号")
        self.ax.set_ylabel("时间间隔 (s)")
        self.ax.set_title("CAN报文时序分析")
        self.ax.legend()
        self.ax.grid(True, alpha=0.3)
        
        self.canvas.draw()
        
    def run_ai_analysis(self):
        """运行AI深度分析"""
        if not self.analysis_results:
            QMessageBox.warning(self, "警告", "请先进行基础分析")
            return
            
        # 这里可以集成更复杂的AI模型
        # 例如使用机器学习算法进行异常检测
        
        self.status_bar.showMessage("AI深度分析中...")
        
        # 模拟AI分析过程
        QTimer.singleShot(2000, self.complete_ai_analysis)
        
    def complete_ai_analysis(self):
        """完成AI分析"""
        # 这里添加实际的AI分析逻辑
        ai_insights = self.generate_advanced_insights(self.analysis_results)
        
        self.ai_result_text.append("\n" + "="*60)
        self.ai_result_text.append("深度分析结果:")
        self.ai_result_text.append("="*60 + "\n")
        self.ai_result_text.append(ai_insights)
        
        self.status_bar.showMessage("AI分析完成")
        
    def generate_advanced_insights(self, results):
        """生成高级分析洞察"""
        insights = ""
        
        # 分析错误模式
        errors = results.get("errors", [])
        
        # 时间模式分析
        time_patterns = self.analyze_time_patterns(errors)
        if time_patterns:
            insights += "⏰ 时间模式检测:\n"
            for pattern in time_patterns:
                insights += f"   - {pattern}\n"
            insights += "\n"
            
        # 相关性分析
        correlations = self.find_correlations(errors)
        if correlations:
            insights += "🔗 错误相关性:\n"
            for corr in correlations:
                insights += f"   - {corr}\n"
            insights += "\n"
            
        # 根本原因推测
        root_causes = self.suggest_root_causes(errors)
        if root_causes:
            insights += "🎯 可能根本原因:\n"
            for cause in root_causes:
                insights += f"   - {cause}\n"
                
        return insights
        
    def analyze_time_patterns(self, errors):
        """分析时间模式"""
        patterns = []
        
        # 检查是否有周期性错误
        if len(errors) > 10:
            # 简单的周期性检测逻辑
            timestamps = [e.get("timestamp", 0) for e in errors]
            intervals = np.diff(sorted(timestamps))
            
            if np.std(intervals) < np.mean(intervals) * 0.3:
                patterns.append("检测到周期性错误模式，周期约"
                               f"{np.mean(intervals):.2f}秒")
                
        return patterns
        
    def find_correlations(self, errors):
        """查找错误相关性"""
        correlations = []
        
        if len(errors) < 2:
            return correlations
            
        # 简单相关性分析
        error_ids = [e.get("id", 0) for e in errors]
        unique_ids = set(error_ids)
        
        for eid in unique_ids:
            count = error_ids.count(eid)
            if count > len(errors) * 0.3:  # 超过30%
                correlations.append(f"ID 0x{eid:03X} 频繁出错 ({count}次)")
                
        return correlations
        
    def suggest_root_causes(self, errors):
        """推测根本原因"""
        causes = []
        
        error_types = [e.get("type", "") for e in errors]
        
        if any("CRC" in t for t in error_types):
            causes.append("软件版本不匹配或通信矩阵错误")
            
        if any("TIMEOUT" in t for t in error_types):
            causes.append("网络负载过高或ECU响应慢")
            
        if any("FRAME" in t for t in error_types):
            causes.append("物理层问题（干扰、连接不良）")
            
        return causes
        
    def export_report(self):
        """导出分析报告"""
        if not hasattr(self, 'analysis_results') or not self.analysis_results:
            QMessageBox.warning(self, "警告", "没有可导出的分析结果，请先进行分析")
            return
            
        # 选择保存路径
        default_name = f"CAN_Analysis_Report_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "导出分析报告",
            default_name,
            "HTML文件 (*.html);;文本文件 (*.txt);;CSV文件 (*.csv);;JSON文件 (*.json)"
        )
        
        if not file_path:
            return  # 用户取消
        
        try:
            # 根据选择的文件类型导出
            if file_path.endswith('.html'):
                self._export_html_report(file_path)
            elif file_path.endswith('.txt'):
                self._export_text_report(file_path)
            elif file_path.endswith('.csv'):
                self._export_csv_report(file_path)
            elif file_path.endswith('.json'):
                self._export_json_report(file_path)
            else:
                # 默认导出为HTML
                if not file_path.endswith('.html'):
                    file_path += '.html'
                self._export_html_report(file_path)
                
            QMessageBox.information(self, "成功", f"报告已成功导出到:\n{file_path}")
            
        except Exception as e:
            QMessageBox.critical(self, "导出失败", f"导出报告时出错:\n{str(e)}")

    def _export_html_report(self, file_path):
        """导出HTML格式报告"""
        import json
        from datetime import datetime
        
        # 获取分析结果
        results = self.analysis_results
        messages = results.get('messages', [])
        errors = results.get('errors', [])
        stats = results.get('statistics', {})
        
        # 构建HTML内容
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <title>CAN/UDS分析报告</title>
            <style>
                body {{ font-family: Arial, sans-serif; margin: 40px; line-height: 1.6; }}
                .header {{ background: linear-gradient(135deg, #2c3e50, #4a6491); 
                        color: white; padding: 30px; border-radius: 10px; 
                        margin-bottom: 30px; }}
                .section {{ margin: 25px 0; padding: 20px; border: 1px solid #e0e0e0; 
                        border-radius: 8px; background: white; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }}
                .error {{ color: #e74c3c; background: #fdf2f2; padding: 5px 10px; border-radius: 4px; }}
                .warning {{ color: #f39c12; background: #fef9f3; padding: 5px 10px; border-radius: 4px; }}
                .info {{ color: #3498db; background: #f0f8ff; padding: 5px 10px; border-radius: 4px; }}
                table {{ border-collapse: collapse; width: 100%; margin: 15px 0; font-size: 14px; }}
                th, td {{ border: 1px solid #ddd; padding: 10px; text-align: left; }}
                th {{ background-color: #f8f9fa; font-weight: bold; }}
                tr:nth-child(even) {{ background-color: #f9f9f9; }}
                .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); 
                            gap: 15px; margin: 20px 0; }}
                .stat-box {{ background: #f8f9fa; padding: 15px; border-radius: 6px; text-align: center; 
                        border-left: 4px solid #3498db; }}
                .stat-value {{ font-size: 24px; font-weight: bold; color: #2c3e50; }}
                .stat-label {{ font-size: 14px; color: #7f8c8d; margin-top: 5px; }}
                h1, h2, h3 {{ color: #2c3e50; }}
                .timestamp {{ font-size: 14px; color: #95a5a6; }}
                .logo {{ font-size: 24px; font-weight: bold; margin-bottom: 10px; }}
            </style>
        </head>
        <body>
            <div class="header">
                <div class="logo">🔍 CAN/UDS分析报告</div>
                <h1>报文分析报告</h1>
                <p class="timestamp">生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
                <p>分析文件: {getattr(self, 'current_file', 'N/A')}</p>
            </div>
            
            <!-- 统计概览 -->
            <div class="section">
                <h2>📊 统计概览</h2>
                <div class="stats-grid">
                    <div class="stat-box">
                        <div class="stat-value">{stats.get('total_messages', 0)}</div>
                        <div class="stat-label">总报文数</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">{len(errors)}</div>
                        <div class="stat-label">错误数量</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">{stats.get('unique_ids', 0)}</div>
                        <div class="stat-label">唯一ID数</div>
                    </div>
                    <div class="stat-box">
                        <div class="stat-value">{stats.get('avg_period_ms', 0):.2f} ms</div>
                        <div class="stat-label">平均周期</div>
                    </div>
                </div>
            </div>
            
            <!-- 错误摘要 -->
            {self._generate_errors_html(errors) if errors else '<div class="section"><h2>✅ 错误检测</h2><p>未检测到错误。</p></div>'}
            
            <!-- 报文摘要 -->
            <div class="section">
                <h2>📨 报文摘要</h2>
                {self._generate_messages_summary_html(messages)}
            </div>
            
            <!-- 详细统计 -->
            <div class="section">
                <h2>📈 详细统计</h2>
                {self._generate_detailed_stats_html(stats)}
            </div>
            
            <div class="section timestamp">
                <p>报告由 CAN/UDS分析工具生成</p>
            </div>
        </body>
        </html>
        """
        
        # 写入文件
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

    def _generate_errors_html(self, errors):
        """生成错误部分的HTML"""
        error_html = '<div class="section"><h2>⚠️ 错误检测</h2>'
        
        # 按严重程度分组
        critical_errors = [e for e in errors if e.get('severity', '').upper() == 'CRITICAL']
        high_errors = [e for e in errors if e.get('severity', '').upper() == 'HIGH']
        medium_errors = [e for e in errors if e.get('severity', '').upper() == 'MEDIUM']
        low_errors = [e for e in errors if e.get('severity', '').upper() == 'LOW']
        
        if critical_errors:
            error_html += f'<h3 class="error">严重错误 ({len(critical_errors)}个)</h3>'
            error_html += '<table><tr><th>ID</th><th>类型</th><th>描述</th><th>时间戳</th></tr>'
            for error in critical_errors[:10]:  # 只显示前10个
                error_html += f'<tr><td>0x{error.get("id", 0):03X}</td><td>{error.get("type", "")}</td>'
                error_html += f'<td>{error.get("description", "")}</td><td>{error.get("timestamp", 0):.6f}</td></tr>'
            error_html += '</table>'
            if len(critical_errors) > 10:
                error_html += f'<p>... 还有 {len(critical_errors)-10} 个严重错误未显示</p>'
        
        if high_errors:
            error_html += f'<h3 class="warning">高级错误 ({len(high_errors)}个)</h3>'
            error_html += '<table><tr><th>ID</th><th>类型</th><th>描述</th></tr>'
            for error in high_errors[:10]:
                error_html += f'<tr><td>0x{error.get("id", 0):03X}</td><td>{error.get("type", "")}</td>'
                error_html += f'<td>{error.get("description", "")}</td></tr>'
            error_html += '</table>'
        
        error_html += '</div>'
        return error_html

    def _generate_messages_summary_html(self, messages):
        """生成报文摘要HTML"""
        if not messages:
            return '<p>没有报文数据</p>'
        
        # 统计最频繁的ID
        id_counts = {}
        for msg in messages:
            msg_id = msg.get('id', 0)
            id_counts[msg_id] = id_counts.get(msg_id, 0) + 1
        
        # 取前10个最频繁的ID
        top_ids = sorted(id_counts.items(), key=lambda x: x[1], reverse=True)[:10]
        
        html = '<h3>最频繁的报文ID</h3><table><tr><th>ID</th><th>数量</th><th>占比</th></tr>'
        total = len(messages)
        
        for msg_id, count in top_ids:
            percentage = (count / total) * 100
            html += f'<tr><td>0x{msg_id:03X}</td><td>{count}</td><td>{percentage:.2f}%</td></tr>'
        
        html += '</table>'
        return html

    def _generate_detailed_stats_html(self, stats):
        """生成详细统计HTML"""
        html = '<table><tr><th>指标</th><th>值</th></tr>'
        
        for key, value in stats.items():
            if isinstance(value, (int, float)):
                if 'period' in key or 'time' in key:
                    display_value = f"{value:.2f}"
                else:
                    display_value = str(value)
                html += f'<tr><td>{key}</td><td>{display_value}</td></tr>'
        
        html += '</table>'
        return html

    def _export_text_report(self, file_path):
        """导出文本格式报告"""
        results = self.analysis_results
        messages = results.get('messages', [])
        errors = results.get('errors', [])
        stats = results.get('statistics', {})
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write("=" * 60 + "\n")
            f.write("            CAN/UDS分析报告\n")
            f.write("=" * 60 + "\n\n")
            
            f.write(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"分析文件: {getattr(self, 'current_file', 'N/A')}\n\n")
            
            f.write("统计概览:\n")
            f.write(f"  总报文数: {stats.get('total_messages', 0)}\n")
            f.write(f"  错误数量: {len(errors)}\n")
            f.write(f"  唯一ID数: {stats.get('unique_ids', 0)}\n")
            f.write(f"  平均周期: {stats.get('avg_period_ms', 0):.2f} ms\n\n")
            
            if errors:
                f.write("检测到的错误:\n")
                for i, error in enumerate(errors, 1):
                    f.write(f"  {i}. [{error.get('severity', 'UNKNOWN')}] ")
                    f.write(f"0x{error.get('id', 0):03X}: {error.get('description', '')}\n")
            else:
                f.write("检测到的错误: 无\n")
            
            f.write("\n" + "=" * 60 + "\n")
            f.write("报告结束\n")

    def _export_csv_report(self, file_path):
        """导出CSV格式报告"""
        import csv
        
        results = self.analysis_results
        messages = results.get('messages', [])
        errors = results.get('errors', [])
        
        # 导出报文数据
        if messages:
            msg_file = file_path.replace('.csv', '_messages.csv')
            with open(msg_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['timestamp', 'id_hex', 'id_dec', 'dlc', 'data_hex', 'direction', 'period_ms'])
                for msg in messages:
                    writer.writerow([
                        msg.get('timestamp', ''),
                        f"0x{msg.get('id', 0):03X}",
                        msg.get('id', ''),
                        msg.get('dlc', ''),
                        msg.get('data_hex', ''),
                        msg.get('direction', ''),
                        f"{msg.get('period', 0):.2f}"
                    ])
        
        # 导出错误数据
        if errors:
            error_file = file_path.replace('.csv', '_errors.csv')
            with open(error_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['severity', 'id_hex', 'type', 'description', 'timestamp'])
                for error in errors:
                    writer.writerow([
                        error.get('severity', ''),
                        f"0x{error.get('id', 0):03X}",
                        error.get('type', ''),
                        error.get('description', ''),
                        error.get('timestamp', '')
                    ])

    def _export_json_report(self, file_path):
        """导出JSON格式报告"""
        import json
        
        report_data = {
            'export_time': datetime.now().isoformat(),
            'source_file': getattr(self, 'current_file', ''),
            'analysis_results': self.analysis_results
        }
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(report_data, f, indent=2, ensure_ascii=False)
                
    def save_report(self, file_path):
        """保存报告"""
        import json
        
        report = {
            "analysis_time": datetime.now().isoformat(),
            "file": self.current_file,
            "results": self.analysis_results
        }
        
        if file_path.endswith('.html'):
            self.export_html(report, file_path)
        elif file_path.endswith('.json'):
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(report, f, indent=2, ensure_ascii=False)
        else:
            self.export_text(report, file_path)
            
    def export_html(self, report, file_path):
        """导出HTML报告"""
        html_template = """
        <!DOCTYPE html>
        <html>
        <head>
            <title>CAN/UDS分析报告</title>
            <style>
                body { font-family: Arial, sans-serif; margin: 40px; }
                .header { background: #2c3e50; color: white; padding: 20px; }
                .section { margin: 20px 0; padding: 15px; border: 1px solid #ddd; }
                .error { color: #e74c3c; }
                .warning { color: #f39c12; }
                .info { color: #3498db; }
                table { border-collapse: collapse; width: 100%; }
                th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
                th { background-color: #f2f2f2; }
            </style>
        </head>
        <body>
            <div class="header">
                <h1>📊 CAN/UDS报文分析报告</h1>
                <p>生成时间: {analysis_time}</p>
                <p>分析文件: {file_name}</p>
            </div>
            
            {content}
        </body>
        </html>
        """
        
        # 构建内容
        content = "<h2>📋 分析摘要</h2>"
        
        # 统计信息
        stats = report["results"].get("statistics", {})
        content += f"""
        <div class="section">
            <h3>统计信息</h3>
            <p>总报文数: {stats.get('total_messages', 0)}</p>
            <p>错误报文数: {stats.get('error_messages', 0)}</p>
            <p>错误率: {(stats.get('error_messages', 0)/max(stats.get('total_messages', 1),1)*100):.2f}%</p>
        </div>
        """
        
        # 错误列表
        errors = report["results"].get("errors", [])
        if errors:
            content += "<h2>❌ 检测到的错误</h2>"
            content += "<div class='section'>"
            content += "<table>"
            content += "<tr><th>ID</th><th>类型</th><th>描述</th><th>严重程度</th></tr>"
            
            for error in errors:
                severity_class = "error" if "critical" in error.get("severity", "").lower() else \
                                "warning" if "warning" in error.get("severity", "").lower() else "info"
                
                content += f"""
                <tr class="{severity_class}">
                    <td>0x{error.get('id', 0):03X}</td>
                    <td>{error.get('type', '')}</td>
                    <td>{error.get('description', '')}</td>
                    <td>{error.get('severity', '')}</td>
                </tr>
                """
                
            content += "</table></div>"
            
        # 替换模板变量
        final_html = html_template.format(
            analysis_time=report["analysis_time"],
            file_name=report["file"],
            content=content
        )
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(final_html)
            
    def update_progress(self, value):
        """更新进度"""
        self.progress_label.setText(f"进度: {value}%")
        
    def on_message_double_click(self, index):
        """报文表格双击事件"""
        row = index.row()
        if row >= 0 and row < self.message_table.rowCount():
            message_id = self.message_table.item(row, 1).text()
            QMessageBox.information(self, "报文详情", 
                                  f"选中报文ID: {message_id}")
                                  
    def on_error_double_click(self, index):
        """错误列表双击事件"""
        item = self.error_tree.currentItem()
        if item:
            error_id = item.text(0)
            error_desc = item.text(2)
            
            # 在表格中高亮显示相关错误
            self.highlight_error_messages(error_id)
            
    def highlight_error_messages(self, error_id):
        """高亮显示错误报文"""
        for row in range(self.message_table.rowCount()):
            item = self.message_table.item(row, 1)
            if item and error_id in item.text():
                # 高亮整行
                for col in range(self.message_table.columnCount()):
                    cell_item = self.message_table.item(row, col)
                    if cell_item:
                        cell_item.setBackground(Qt.yellow)
                        
        # 滚动到第一个匹配项
        for row in range(self.message_table.rowCount()):
            item = self.message_table.item(row, 1)
            if item and error_id in item.text():
                self.message_table.scrollToItem(item)
                break
                
    def compare_files(self):
        """对比分析多个文件"""
        QMessageBox.information(self, "功能预告", 
                              "对比分析功能正在开发中...")
        
    def on_analysis_completed(self, results):
        """分析完成处理"""
        print(f"[DEBUG] 分析完成，结果类型: {type(results)}")
        print(f"[DEBUG] 结果包含的键: {results.keys() if isinstance(results, dict) else 'N/A'}")
        
        if "error" in results:
            error_msg = results["error"]
            print(f"[DEBUG] 分析出错: {error_msg}")
            QMessageBox.critical(self, "错误", f"分析失败: {error_msg}")
            self.status_bar.showMessage("分析失败")
            if self.current_file:
                self.update_file_tree_status(self.current_file, "分析失败", Qt.red)
            return
        
        # 验证数据格式
        try:
            self._validate_analysis_results(results)
            print(f"[DEBUG] 数据验证通过")
        except Exception as e:
            print(f"[DEBUG] 数据验证失败: {e}")
            QMessageBox.critical(self, "数据格式错误", 
                            f"分析结果数据格式不正确:\n{str(e)}\n\n"
                            f"可能是日志文件格式不兼容。")
            return
        
        # 检查是否有消息数据
        messages = results.get('messages', [])
        print(f"[DEBUG] 消息数量: {len(messages)}")
        if messages:
            print(f"[DEBUG] 第一条消息示例: {messages[0]}")
        
        # 更新文件树状态为成功    
        if self.current_file:
            self.update_file_tree_status(self.current_file, "分析完成", Qt.darkGreen)
            
        # 保存分析结果
        self.analysis_results = results
        
        # 更新显示
        self.update_display(results)
        
        # 重新启用工具栏按钮
        if hasattr(self, 'current_analyze_action'):
            self.current_analyze_action.setEnabled(True)
        
        self.status_bar.showMessage("分析完成")
        print(f"[DEBUG] 显示更新完成")
    
    def _validate_analysis_results(self, results: Dict):
        """验证分析结果的数据格式"""
        messages = results.get('messages', [])
        
        for i, msg in enumerate(messages):
            # 检查时间戳
            timestamp = msg.get('timestamp')
            if timestamp is None:
                raise ValueError(f"报文 {i} 缺少时间戳")
            
            # 如果是字符串时间戳，尝试解析多种格式
            if isinstance(timestamp, str):
                try:
                    # 先尝试转换为浮点数
                    msg['timestamp'] = float(timestamp)
                except ValueError:
                    try:
                        # 尝试解析为常见的时间格式
                        parsed_ts = self._parse_timestamp_string(timestamp)
                        msg['timestamp'] = parsed_ts
                        msg['original_timestamp'] = timestamp  # 保存原始字符串
                    except ValueError as e:
                        raise ValueError(f"报文 {i} 的时间戳格式无效: {timestamp}")
            
            # 检查ID
            msg_id = msg.get('id')
            if msg_id is None:
                raise ValueError(f"报文 {i} 缺少ID")
            
            if isinstance(msg_id, str):
                try:
                    if msg_id.startswith('0x'):
                        msg['id'] = int(msg_id, 16)
                    else:
                        msg['id'] = int(msg_id)
                except ValueError:
                    raise ValueError(f"报文 {i} 的ID格式无效: {msg_id}")
                
    def _parse_timestamp_string(self, timestamp_str: str) -> float:
        """解析时间戳字符串，返回浮点数秒数"""
        from datetime import datetime
        import re
        
        # 格式: 08-20-10:17:15.80586 (月-日-时:分:秒.微秒)
        try:
            # 检查是否是 "08-20-10:17:15.80586" 格式
            pattern = r'(\d{2})-(\d{2})-(\d{2}):(\d{2}):(\d{2})\.(\d+)'
            match = re.match(pattern, timestamp_str)
            
            if match:
                month, day, hour, minute, second, microsecond = match.groups()
                
                # 获取当前年份（假设是今年的日志）
                current_year = datetime.now().year
                
                # 创建datetime对象
                dt = datetime(
                    year=current_year,
                    month=int(month),
                    day=int(day),
                    hour=int(hour),
                    minute=int(minute),
                    second=int(second),
                    microsecond=int(microsecond.ljust(6, '0')[:6])
                )
                
                # 返回自epoch以来的秒数（浮点数）
                return dt.timestamp()
            
            # 尝试其他常见格式
            formats = [
                '%Y-%m-%d %H:%M:%S.%f',
                '%Y-%m-%d %H:%M:%S',
                '%Y/%m/%d %H:%M:%S',
                '%m-%d %H:%M:%S.%f',
                '%H:%M:%S.%f',
            ]
            
            for fmt in formats:
                try:
                    dt = datetime.strptime(timestamp_str, fmt)
                    # 对于没有年份的格式，添加当前年份
                    if '%Y' not in fmt:
                        dt = dt.replace(year=datetime.now().year)
                    return dt.timestamp()
                except ValueError:
                    continue
            
            # 如果都不匹配，抛出异常
            raise ValueError(f"无法解析时间戳格式: {timestamp_str}")
            
        except Exception as e:
            raise ValueError(f"时间戳解析失败: {timestamp_str} - {str(e)}")
        
    
    def _get_problem_description(self, problem_type, msg):
        """获取问题描述"""
        problem_descriptions = {
            'TIMING_ANOMALY': '时间间隔异常',
            'LENGTH_MISMATCH': '数据长度不匹配',
            'DUPLICATE_MESSAGE': '重复报文',
            'CRC_ERROR': 'CRC校验错误',
            'TIMEOUT': '超时错误',
            'FRAME_ERROR': '帧格式错误'
        }
        return problem_descriptions.get(problem_type, '未知问题')
    
    def _get_problem_tooltip(self, msg):
        """获取问题报文的详细提示"""
        problem_type = msg.get('problem_type', '')
        tooltip = f"问题类型: {problem_type}\n"
        
        if problem_type == 'TIMING_ANOMALY':
            tooltip += f"异常间隔: {msg.get('interval', 0):.3f}s\n"
            tooltip += f"平均间隔: {msg.get('avg_interval', 0):.3f}s\n"
            tooltip += f"比率: {msg.get('ratio', 0):.1f}倍"
        elif problem_type == 'LENGTH_MISMATCH':
            tooltip += f"期望长度: {msg.get('expected_length', 0)}\n"
            tooltip += f"实际长度: {msg.get('actual_length', 0)}"
        elif problem_type == 'DUPLICATE_MESSAGE':
            tooltip += f"重复间隔: {msg.get('interval', 0):.3f}s"
        
        return tooltip
    
    def _update_detailed_statistics(self, stats):
        """更新详细统计信息"""
        detailed_text = "详细统计信息:\n"
        detailed_text += "=" * 50 + "\n\n"
        
        # 基础统计
        detailed_text += "📊 基础统计:\n"
        detailed_text += f"  总报文数: {stats.get('total_messages', 0)}\n"
        detailed_text += f"  唯一ID数量: {stats.get('unique_ids', 0)}\n"
        detailed_text += f"  平均周期: {stats.get('avg_period', 0):.2f}ms\n"
        detailed_text += f"  最大周期: {stats.get('max_period', 0):.2f}ms\n"
        detailed_text += f"  最小周期: {stats.get('min_period', 0):.2f}ms\n\n"
        
        # 问题报文统计
        if 'problem_message_count' in stats:
            problem_count = stats.get('problem_message_count', 0)
            problem_rate = stats.get('problem_message_rate', 0)
            
            detailed_text += "🔍 问题报文统计:\n"
            detailed_text += f"  问题报文数量: {problem_count}\n"
            detailed_text += f"  问题报文比例: {problem_rate:.2f}%\n\n"
            
            # 问题类型分布
            problem_types = stats.get('problem_type_distribution', {})
            if problem_types:
                detailed_text += "📋 问题类型分布:\n"
                for ptype, count in problem_types.items():
                    ptype_percentage = (count / max(problem_count, 1)) * 100
                    detailed_text += f"  {ptype}: {count} ({ptype_percentage:.1f}%)\n"
                detailed_text += "\n"
        
        # 报文类型分布
        msg_types = stats.get('message_type_distribution', {})
        if msg_types:
            detailed_text += "📨 报文类型分布:\n"
            for mtype, count in msg_types.items():
                mtype_percentage = (count / max(stats.get('total_messages', 1), 1)) * 100
                detailed_text += f"  {mtype}: {count} ({mtype_percentage:.1f}%)\n"
            detailed_text += "\n"
        
        # 错误分布
        error_dist = stats.get("error_distribution", {})
        if error_dist:
            detailed_text += "❌ 错误分布:\n"
            for etype, count in error_dist.items():
                etype_percentage = (count / max(stats.get('total_messages', 1), 1)) * 100
                detailed_text += f"  {etype}: {count} ({etype_percentage:.1f}%)\n"
        
        # 在setup_stats_tab方法中调用时设置
        if hasattr(self, 'stats_details'):
            self.stats_details.setPlainText(detailed_text)
    
    def setup_message_tab(self):
        layout = QVBoxLayout(self.message_tab)
        
        # 控制栏
        control_layout = QHBoxLayout()
        
        # 过滤复选框
        self.show_all_checkbox = QCheckBox("显示全部报文")
        self.show_all_checkbox.setChecked(True)  # 默认选中
        self.show_all_checkbox.stateChanged.connect(self.filter_messages_by_checkbox)
        control_layout.addWidget(self.show_all_checkbox)
        
        control_layout.addStretch()
        
        # 搜索栏
        control_layout.addWidget(QLabel("搜索:"))
        self.search_input = QLineEdit()
        self.search_input.setMaximumHeight(30)
        self.search_input.setMaximumWidth(200)
        self.search_input.setPlaceholderText("输入ID或数据...")
        self.search_input.textChanged.connect(self.filter_messages_by_checkbox)  # 实时搜索
        control_layout.addWidget(self.search_input)
        
        control_layout.addStretch()
        
        # 状态标签
        self.table_status_label = QLabel("显示全部报文")
        self.table_status_label.setStyleSheet("color: #666;")
        control_layout.addWidget(self.table_status_label)
        
        layout.addLayout(control_layout)
        
        # 报文表格
        self.message_table = QTableWidget()
        self.message_table.setColumnCount(9)
        self.message_table.setHorizontalHeaderLabels([
            "时间戳","报文类型", "ID", "方向", "长度", "数据", "周期(ms)", "状态", "备注"
        ])
        self.message_table.setAlternatingRowColors(True)
        
        # 设置表格属性，保持行号不变
        self.message_table.verticalHeader().setVisible(True)
        
        layout.addWidget(self.message_table)
    
    def filter_messages_by_checkbox(self):
        """根据复选框过滤报文"""
        if not hasattr(self, 'analysis_results') or not self.analysis_results:
            return
            
        messages = self.analysis_results.get("messages", [])
        if not messages or self.message_table.rowCount() == 0:
            return
            
        show_all = self.show_all_checkbox.isChecked()
        search_text = self.search_input.text().strip().lower()
        
        visible_count = 0
        total_count = len(messages)
        
        if show_all:
            # 显示全部报文
            for row in range(self.message_table.rowCount()):
                should_show = True
                
                # 根据搜索文本过滤
                if should_show and search_text:
                    found = False
                    for col in range(self.message_table.columnCount()):
                        item = self.message_table.item(row, col)
                        if item and search_text in item.text().lower():
                            found = True
                            break
                    should_show = found
                
                # 设置行可见性
                self.message_table.setRowHidden(row, not should_show)
                
                if should_show:
                    visible_count += 1
        else:
            # 只显示问题报文及其前后各5条报文
            # 首先找出所有问题报文的行索引
            problem_row_indices = []
            for row in range(self.message_table.rowCount()):
                status_item = self.message_table.item(row, 6)
                if status_item and "正常" not in status_item.text() and "正常" not in status_item.text():
                    problem_row_indices.append(row)
            
            # 创建要显示的行集合（问题报文及其前后各5条）
            rows_to_show = set()
            for problem_row in problem_row_indices:
                # 添加问题报文本身
                rows_to_show.add(problem_row)
                
                # 添加前5条报文
                for i in range(1, 6):
                    prev_row = problem_row - i
                    if prev_row >= 0:
                        rows_to_show.add(prev_row)
                
                # 添加后5条报文
                for i in range(1, 6):
                    next_row = problem_row + i
                    if next_row < self.message_table.rowCount():
                        rows_to_show.add(next_row)
            
            # 根据搜索文本进一步过滤
            for row in range(self.message_table.rowCount()):
                should_show = row in rows_to_show
                
                # 根据搜索文本过滤
                if should_show and search_text:
                    found = False
                    for col in range(self.message_table.columnCount()):
                        item = self.message_table.item(row, col)
                        if item and search_text in item.text().lower():
                            found = True
                            break
                    should_show = found
                
                # 设置行可见性
                self.message_table.setRowHidden(row, not should_show)
                
                if should_show:
                    visible_count += 1
        
        # 更新状态标签
        self._update_filter_status(show_all, visible_count, total_count, search_text)
    
    def _update_filter_status(self, show_all, visible_count, total_count, search_text):
        """更新过滤状态标签"""
        if show_all:
            status_text = f"显示全部报文"
        else:
            status_text = f"仅显示错误/问题报文"
            
        status_text += f" ({visible_count}/{total_count} 条)"
        
        if search_text:
            status_text += f" | 搜索: '{search_text}'"
            
        self.table_status_label.setText(status_text)
    
    
    def _get_problem_description(self, problem_type, msg):
        """获取问题描述"""
        problem_descriptions = {
            'TIMING_ANOMALY': '时间间隔异常',
            'LENGTH_MISMATCH': '数据长度不匹配',
            'DUPLICATE_MESSAGE': '重复报文',
            'CRC_ERROR': 'CRC校验错误',
            'TIMEOUT': '超时错误',
            'FRAME_ERROR': '帧格式错误'
        }
        return problem_descriptions.get(problem_type, '未知问题')
    
    def _get_problem_tooltip(self, msg):
        """获取问题报文的详细提示"""
        problem_type = msg.get('problem_type', '')
        tooltip = f"问题类型: {problem_type}\n"
        
        if problem_type == 'TIMING_ANOMALY':
            tooltip += f"异常间隔: {msg.get('interval', 0):.3f}s\n"
            tooltip += f"平均间隔: {msg.get('avg_interval', 0):.3f}s\n"
            tooltip += f"比率: {msg.get('ratio', 0):.1f}倍"
        elif problem_type == 'LENGTH_MISMATCH':
            tooltip += f"期望长度: {msg.get('expected_length', 0)}\n"
            tooltip += f"实际长度: {msg.get('actual_length', 0)}"
        elif problem_type == 'DUPLICATE_MESSAGE':
            tooltip += f"重复间隔: {msg.get('interval', 0):.3f}s"
        
        return tooltip
    
    def update_display(self, results):
        """更新显示"""
        print(f"[DEBUG] update_display 被调用")
        print(f"[DEBUG] 结果类型: {type(results)}")
        
        # 保存结果
        self.analysis_results = results
        print(f"[DEBUG] 已保存分析结果")
        
        # 获取消息列表
        messages = results.get("messages", [])
        print(f"[DEBUG] 消息数量: {len(messages)}")
        
        if not messages:
            print(f"[WARNING] 没有消息数据!")
            # 尝试从其他键获取消息数据
            for key in results.keys():
                if 'message' in key.lower():
                    print(f"[DEBUG] 找到可能的消息键: {key}")
                    if isinstance(results[key], list):
                        messages = results[key]
                        print(f"[DEBUG] 使用键 '{key}' 找到 {len(messages)} 条消息")
                        break
        
        # 更新报文表格（这会设置 self.all_messages）
        print(f"[DEBUG] 开始更新报文表格...")
        self.update_message_table(messages)
        print(f"[DEBUG] 报文表格更新完成")
        
        # 更新其他UI组件
        errors = results.get("errors", [])
        print(f"[DEBUG] 错误数量: {len(errors)}")
        #self.update_error_tree(errors)
        
        stats = results.get("statistics", {})
        print(f"[DEBUG] 统计信息: {stats}")
        self.update_statistics(stats)
        
        # 更新AI分析
        self.update_ai_analysis(results)
        
        # 应用过滤
        print(f"[DEBUG] 应用过滤...")
        QTimer.singleShot(100, self.filter_messages_by_checkbox)
        print(f"[DEBUG] 显示更新完成")