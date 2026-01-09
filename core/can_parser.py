import pandas as pd
import re
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple, Union

class CANParser:
    """CAN日志解析器"""
    
    def parse_file(self, file_path):
        """
        解析CAN日志文件
        支持多种格式：ASC, BLF, CSV等
        """
        try:
            print(f"[CANParser] 开始解析文件: {file_path}")
            
            # 根据文件扩展名选择解析方法
            if file_path.lower().endswith('.csv'):
                return self._parse_csv(file_path)
            elif file_path.lower().endswith('.txt'):
                return self._parse_txt(file_path)
            elif file_path.lower().endswith('.asc'):
                return self._parse_asc(file_path)
            else:
                # 默认按文本文件解析
                return self._parse_text(file_path)
                
        except Exception as e:
            print(f"[CANParser] 解析文件时出错: {e}")
            import traceback
            traceback.print_exc()
            return {"error": f"解析失败: {str(e)}"}
    
    def _parse_csv(self, file_path):
        """解析CSV格式文件"""
        messages = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            print(f"[CANParser] CSV文件行数: {len(lines)}")
            
            for i, line in enumerate(lines):
                line = line.strip()
                if not line:
                    continue
                    
                # 尝试不同格式
                if i == 0 and "Chn,Timestamp,R/W,ID,DLC,Data" in line:
                    # 标准CSV格式
                    continue  # 跳过表头
                
                # 分割行
                parts = line.split(',')
                
                if len(parts) >= 5:
                    timestamp = parts[0].strip()
                    can_id = parts[1].strip()
                    direction = parts[2].strip()
                    data_field = parts[3].strip() if len(parts) > 3 else ""
                    
                    # 处理可能的数据格式
                    if not data_field and len(parts) > 4:
                        # 尝试其他列
                        for j in range(3, len(parts)):
                            if parts[j].strip():
                                data_field = parts[j].strip()
                                break
                    
                    # 提取ID数字
                    id_hex = can_id
                    try:
                        # 尝试转换为十进制
                        if can_id.startswith('0x'):
                            id_dec = int(can_id, 16)
                        else:
                            id_dec = int(can_id)
                    except:
                        id_dec = 0
                    
                    # 解析数据字段
                    data_bytes = []
                    if data_field:
                        # 移除空格和分隔符
                        clean_data = data_field.replace(' ', '').replace(',', '')
                        # 按字节分割
                        for j in range(0, len(clean_data), 2):
                            byte_str = clean_data[j:j+2]
                            if byte_str:
                                try:
                                    data_bytes.append(int(byte_str, 16))
                                except:
                                    pass
                    
                    message = {
                        'timestamp': timestamp,
                        'timestamp_float': self._parse_timestamp(timestamp),
                        'id': id_dec,
                        'id_hex': f"0x{id_dec:03X}",
                        'direction': direction,
                        'dlc': len(data_bytes),
                        'data_hex': data_field,
                        'data_bytes': data_bytes,
                        'is_error': False,
                        'is_warning': False,
                        'status': '正常' if direction == 'Rx' else '发送',
                        'period': 0,
                        'note': ''
                    }
                    
                    messages.append(message)
                    
            print(f"[CANParser] 解析完成，共 {len(messages)} 条消息")
            return {'messages': messages, 'format': 'csv'}
            
        except Exception as e:
            print(f"[CANParser] CSV解析错误: {e}")
            return {'messages': [], 'error': str(e)}
    
    def _parse_txt(self, file_path):
        """解析文本格式文件"""
        messages = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            
            print(f"[CANParser] TXT文件行数: {len(lines)}")
            
            # 常见格式的正则表达式
            patterns = [
                # 格式: 时间戳 ID 方向 数据
                r'(\d+\.\d+)\s+(\w+)\s+([TR]x?)\s+([0-9A-F\s]+)',
                # 格式: (时间) ID [DLC] 数据
                r'\((\d+\.\d+)\)\s+(\w+)\s+\[(\d+)\]\s+([0-9A-F\s]+)',
            ]
            
            for line in lines:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                
                for pattern in patterns:
                    match = re.search(pattern, line)
                    if match:
                        groups = match.groups()
                        timestamp = groups[0]
                        can_id = groups[1]
                        direction = 'Rx' if 'R' in groups[2] else 'Tx'
                        
                        # 解析数据
                        data_field = groups[-1].strip()
                        
                        # 提取ID
                        try:
                            if can_id.startswith('0x'):
                                id_dec = int(can_id, 16)
                            else:
                                id_dec = int(can_id, 16) if all(c in '0123456789ABCDEF' for c in can_id.upper()) else int(can_id)
                        except:
                            id_dec = 0
                        
                        message = {
                            'timestamp': timestamp,
                            'timestamp_float': float(timestamp),
                            'id': id_dec,
                            'id_hex': f"0x{id_dec:03X}",
                            'direction': direction,
                            'dlc': len(data_field.split()),
                            'data_hex': data_field,
                            'data_bytes': [int(b, 16) for b in data_field.split() if b],
                            'is_error': False,
                            'is_warning': False,
                            'status': '正常',
                            'period': 0,
                            'note': ''
                        }
                        
                        messages.append(message)
                        break
            
            print(f"[CANParser] 解析完成，共 {len(messages)} 条消息")
            return {'messages': messages, 'format': 'txt'}
            
        except Exception as e:
            print(f"[CANParser] TXT解析错误: {e}")
            return {'messages': [], 'error': str(e)}
    
    def _parse_asc(self, file_path):
        """解析ASC格式文件"""
        # ASC格式比较复杂，这里简化处理
        return self._parse_text(file_path)
    
    def _parse_text(self, file_path):
        """通用文本解析"""
        return self._parse_txt(file_path)
    
    def _parse_timestamp(self, timestamp_str):
        """解析时间戳字符串为浮点数"""
        try:
            # 处理格式: 08-20-10:17:15.80586
            if '-' in timestamp_str and ':' in timestamp_str:
                # 提取最后的时间部分
                time_part = timestamp_str.split()[-1]  # 取最后一部分
                time_part = time_part.split('-')[-1]  # 取-后的部分
                
                # 分割时:分:秒.毫秒
                parts = time_part.replace('.', ':').split(':')
                if len(parts) >= 4:
                    hours = float(parts[0])
                    minutes = float(parts[1])
                    seconds = float(parts[2])
                    milliseconds = float(parts[3]) if len(parts) > 3 else 0
                    
                    total_seconds = hours * 3600 + minutes * 60 + seconds + milliseconds / 1000000
                    return total_seconds
                
            # 直接尝试转换为浮点数
            return float(timestamp_str)
        except:
            return 0.0
    def _build_context(self, messages: List[Dict]) -> Dict:
        """构建分析上下文"""
        context = {
            'last_seen': {},
            'expected_intervals': {},
            'sequence_numbers': {}
        }
        
        # 计算每个ID的平均间隔作为预期间隔
        intervals_by_id = {}
        last_time_by_id = {}
        
        for msg in messages:
            # 确保时间戳是数值类型
            msg_id = msg.get('id', 0)
            current_time = msg.get('timestamp', 0)
            
            # 如果时间戳是字符串，转换为浮点数
            if isinstance(current_time, str):
                try:
                    current_time = float(current_time)
                except ValueError:
                    continue  # 跳过无效的时间戳
            
            if msg_id in last_time_by_id:
                interval = current_time - last_time_by_id[msg_id]
                if msg_id not in intervals_by_id:
                    intervals_by_id[msg_id] = []
                intervals_by_id[msg_id].append(interval)
                
            last_time_by_id[msg_id] = current_time
            
        # 计算平均间隔
        for msg_id, intervals in intervals_by_id.items():
            if intervals:
                avg_interval = sum(intervals) / len(intervals)
                context['expected_intervals'][msg_id] = avg_interval
                
        return context
    
    def _check_timeout(self, message: Dict, context: Dict) -> bool:
        """检查超时"""
        msg_id = message.get('id', 0)
        
        # 确保时间戳是数值类型
        current_time = message.get('timestamp', 0)
        if isinstance(current_time, str):
            try:
                current_time = float(current_time)
            except ValueError:
                return False  # 无效时间戳
        
        if 'last_seen' in context and msg_id in context['last_seen']:
            last_time = context['last_seen'][msg_id]
            expected_interval = context.get('expected_intervals', {}).get(msg_id, 0.1)  # 默认100ms
            
            if current_time - last_time > expected_interval * 3:  # 3倍超时
                return True
                
        # 更新最后看到时间
        if 'last_seen' not in context:
            context['last_seen'] = {}
        context['last_seen'][msg_id] = current_time
        return False
    