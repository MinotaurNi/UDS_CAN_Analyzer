from typing import List, Dict, Any, Optional, Tuple, Union

class ErrorDetector:
    """错误检测器"""
    
    def analyze(self, data):
        """
        分析数据，检测错误
        返回分析结果
        """
        print(f"[ErrorDetector] 开始分析数据...")
                
        # 处理不同的输入格式
        if isinstance(data, dict):
            if 'messages' not in data:
                return {
                    'messages': [],
                    'errors': [],
                    'statistics': {},
                    'status': 'no_data'
                }
            messages = data['messages']
        elif isinstance(data, list):
            messages = data
        else:
            return {
                'messages': [],
                'errors': [],
                'statistics': {},
                'status': 'no_data'
            }
        
        errors = []
        
        print(f"[ErrorDetector] 分析 {len(messages)} 条消息")
        
        # 检测各种错误
        """
        errors.extend(self._detect_crc_errors(messages))
        errors.extend(self._detect_timeout_errors(messages))
        errors.extend(self._detect_frame_errors(messages))
        errors.extend(self._detect_uds_errors(messages))
        """
        errors.append(self._uds_error_analysis(messages))
        # 更新消息状态
        self._update_message_status(messages, errors)
        
        # 计算统计信息
        statistics = self._calculate_statistics(messages, errors)
        error_info = [error_dict['description'] for error_dict in errors[0]]
        type_info = [type_dict['type'] for type_dict in errors[0]]
        severity_info =[severity_dict['severity'] for severity_dict in errors[0]]
        
        for i,msg in enumerate(messages):
            if severity_info[i] == 'ERROR':
                msg['is_error'] = True              
            elif severity_info[i] == 'WARNING':
                msg['is_warning'] = True
            msg['type'] = type_info[i]    
            msg['note'] = error_info[i]
            
        print(f"[ErrorDetector] 分析完成，发现 {len(errors)} 个错误")
        
        return {
            'messages': messages,
            'errors': errors,
            'statistics': statistics,
            'status': 'completed'
        }
    
    def _uds_error_analysis(self,messages):
        """UDS服务代码"""
        uds_services = {
                0x10: "诊断会话控制",
                0x11: "ECU复位",
                0x22: "读取数据标识",
                0x27: "安全访问",
                0x28: "通信控制",
                0x2E: "写入数据标识",
                0x3E: "待机握手",
                0x85: "故障码控制",
                0x19: "读取故障码",
                0x14: "清除故障码",
                0x31: "例程控制",
                0x2F: "输入输出控制",
                0x34: "请求下载",
                0x35: "请求上传",
                0x36: "数据传输",
                0x37: "请求退出传输",
                0x38: "请求文件传输"
            }
        """检测UDS错误"""
        errors = []
        all_timestamp = [msg.get('timestamp') for msg in messages]
        FrameTy = ['单帧','首帧','连续帧','流控帧']
        i=0
        for msg in messages:
            data_bytes = self._convert_string_to_bytes(msg.get('data_hex',''))            
            msg['Frame_type'] = FrameTy[data_bytes[0]>>4]
            
            if msg['direction'] == 'TX':
                if len(data_bytes) < 2:
                    errors.append({
                        'id': msg['id'],
                        'type': 'SHORT',
                        'description': f'{msg['data_hex']}发送报文少于2个字节',
                        'severity': 'ERROR',
                        'timestamp': msg['timestamp']
                    })
                elif self._confirm_Frame_Type(data_bytes) not in uds_services:
                    errors.append({
                        'id': msg['id'],
                        'type': 'UDS_NRC',
                        'description': f'UDS无此服务代码: 服务0x{data_bytes[1]:02X},',
                        'severity': 'ERROR',
                        'timestamp': msg['timestamp']
                    })
                elif msg['dlc'] != len(data_bytes):
                        errors.append({
                            'id': msg['id'],
                            'type': 'FRAME_LENGTH',
                            'description': f'发送数据长度不匹配: DLC={msg['dlc']}, 实际长度={len(data_bytes)}',
                            'severity': 'ERROR',
                            'timestamp': msg['timestamp']
                            })
                elif i != 0 and (all_timestamp[i] - all_timestamp[i-1]) > 1:
                        errors.append({
                                    'id': msg['id'],
                                    'type': 'TIMEOUT',
                                    'description': f'ID 0x{msg['id']:03X} 消息间隔过长: {(all_timestamp[i] - all_timestamp[i-1]):.2f}秒',
                                    'severity': 'ERROR',
                                    'timestamp': msg['timestamp']
                                    })
                else:
                    errors.append({
                        'id': msg['id'],
                        'type': 'OK',
                        'description': f'OK',
                        'severity': 'OK',
                        'timestamp': msg['timestamp']
                    })
            else:
                if data_bytes and data_bytes[1] == 0x7F and (data_bytes[0]>>4 == 0):  # 否定响应
                    if len(data_bytes) >= 3:
                        failed_service = data_bytes[2]
                        error_code = data_bytes[3]                        
                        error_desc = self._get_uds_error_desc(error_code)                        
                        errors.append({
                            'id': msg['id'],
                            'type': 'UDS_NRC',
                            'description': f'UDS否定响应: 服务0x{failed_service:02X}, 错误码0x{error_code:02X} ({error_desc})',
                            'severity': 'WARNING' if error_code in [0x78] else 'ERROR',
                            'timestamp': msg['timestamp']
                        })
                elif msg['dlc'] != len(data_bytes):
                    errors.append({
                        'id': msg['id'],
                        'type': 'FRAME_LENGTH',
                        'description': f'接收数据长度不匹配: DLC={msg['dlc']}, 实际长度={len(data_bytes)}',
                        'severity': 'ERROR',
                        'timestamp': msg['timestamp']
                        })
                elif i != 0 and (all_timestamp[i] - all_timestamp[i-1]) > 1:
                    errors.append({
                                'id': msg['id'],
                                'type': 'TIMEOUT',
                                'description': f'ID 0x{msg['id']:03X} 消息间隔过长: {(all_timestamp[i] - all_timestamp[i-1]):.2f}秒',
                                'severity': 'ERROR',
                                'timestamp': msg['timestamp']
                                })
                    
                else:
                    errors.append({
                    'id': msg['id'],
                    'type': 'OK',
                    'description': f'OK',
                    'severity': 'OK',
                    'timestamp': msg['timestamp']
                    })
            i += 1
                
        return errors
            
                    
    def _confirm_Frame_Type(self,message):
        FType = message[0] >> 4            
        if FType == 0:
            return message[1]
        elif FType == 1:
            return message[2]
        else:
            return 0x10
        
    def _convert_string_to_bytes(self, data_str):
        """将字符串转换为字节数组"""
        if not data_str:
            return []
        
        try:
            # 情况1：字符串是十六进制格式，如 "01 02 03 04"
            if ' ' in data_str:
                # 按空格分割
                hex_parts = data_str.strip().split()
                bytes_list = []
                for part in hex_parts:
                    try:
                        byte_val = int(part, 16)
                        bytes_list.append(byte_val)
                    except:
                        pass
                return bytes_list
            
            # 情况2：字符串是紧凑十六进制格式，如 "01020304"
            elif all(c in '0123456789ABCDEFabcdef' for c in data_str.replace(' ', '')):
                hex_str = data_str.replace(' ', '')
                bytes_list = []
                for i in range(0, len(hex_str), 2):
                    if i + 2 <= len(hex_str):
                        try:
                            byte_val = int(hex_str[i:i+2], 16)
                            bytes_list.append(byte_val)
                        except:
                            pass
                return bytes_list
            
            # 情况3：字符串是列表表示，如 "[1, 2, 3, 4]" 或 "1,2,3,4"
            elif data_str.startswith('[') and data_str.endswith(']'):
                # 移除括号，分割
                inner_str = data_str[1:-1]
                parts = inner_str.split(',')
                bytes_list = []
                for part in parts:
                    try:
                        byte_val = int(part.strip())
                        bytes_list.append(byte_val)
                    except:
                        pass
                return bytes_list
            
            # 情况4：逗号分隔的数字，如 "1,2,3,4"
            elif ',' in data_str:
                parts = data_str.split(',')
                bytes_list = []
                for part in parts:
                    try:
                        byte_val = int(part.strip())
                        bytes_list.append(byte_val)
                    except:
                        pass
                return bytes_list
            
            # 情况5：纯数字字符串
            else:
                try:
                    # 尝试直接转换
                    num = int(data_str)
                    return [num]
                except:
                    return []
                    
        except Exception as e:
            print(f"[ERROR] 转换字符串 '{data_str}' 到字节数组失败: {e}")
            return []
    
    def _detect_crc_errors(self, messages):
        """检测CRC错误"""
        errors = []
        for msg in messages:
            data_bytes = self._convert_string_to_bytes(msg.get('data_hex',''))
            if len(data_bytes) >= 2:
                # 简单的CRC检查示例
                # 这里应该根据实际协议实现
                pass
        
        return errors
    
    def _detect_timeout_errors(self, messages):
        """检测超时错误"""
        errors = []
        
        if len(messages) < 2:
            return errors
        
        # 按ID分组
        id_messages = {}
        for msg in messages:
            msg_id = msg['id']
            # 确保timestamp_float存在
            timestamp = msg.get('timestamp', 0)
            if 'timestamp_float' not in msg:
                try:
                    msg['timestamp_float'] = float(timestamp)
                except:
                    msg['timestamp_float'] = 0.0
            
            if msg_id not in id_messages:
                id_messages[msg_id] = []
            id_messages[msg_id].append(msg)
        
        # 检查每个ID的消息间隔
        for msg_id, msg_list in id_messages.items():
            if len(msg_list) > 1:
                # 按时间排序
                sorted_msgs = sorted(msg_list, key=lambda x: x['timestamp_float'])
                
                # 计算间隔
                for i in range(1, len(sorted_msgs)):
                    time_diff = sorted_msgs[i]['timestamp_float'] - sorted_msgs[i-1]['timestamp_float']
                    
                    # 如果间隔超过1秒，认为是超时
                    if time_diff > 1.0:
                        errors.append({
                            'id': msg_id,
                            'type': 'TIMEOUT',
                            'description': f'ID 0x{msg_id:03X} 消息间隔过长: {time_diff:.2f}秒',
                            'severity': 'WARNING',
                            'timestamp': sorted_msgs[i]['timestamp']
                        })
        
        return errors
    
    def _detect_frame_errors(self, messages):
        """检测帧错误"""
        errors = []
        
        for msg in messages:
            # 检查数据长度
            dlc = msg.get('dlc', 0)
            data_bytes = msg.get('data_bytes', [])
            
            if dlc != len(data_bytes):
                errors.append({
                    'id': msg['id'],
                    'type': 'FRAME_LENGTH',
                    'description': f'数据长度不匹配: DLC={dlc}, 实际长度={len(data_bytes)}',
                    'severity': 'ERROR',
                    'timestamp': msg['timestamp']
                })
        
        return errors
    
    def _detect_uds_errors(self, messages):        
        """UDS服务代码"""
        uds_services = {
                0x10: "诊断会话控制",
                0x11: "ECU复位",
                0x22: "读取数据标识",
                0x27: "安全访问",
                0x28: "通信控制",
                0x2E: "写入数据标识",
                0x3E: "待机握手",
                0x85: "故障码控制",
                0x19: "读取故障码",
                0x14: "清除故障码",
                0x31: "例程控制",
                0x2F: "输入输出控制",
                0x34: "请求下载",
                0x35: "请求上传",
                0x36: "数据传输",
                0x37: "请求退出传输",
                0x38: "请求文件传输"
            }
        """检测UDS错误"""
        errors = []
        
        for msg in messages:
            data_bytes = self._convert_string_to_bytes(msg.get('data_hex',''))
            if msg['direction'] == 'RX':                
                if data_bytes and data_bytes[1] == 0x7F:  # 否定响应
                    if len(data_bytes) >= 3:
                        failed_service = data_bytes[2]
                        error_code = data_bytes[3]
                        
                        error_desc = self._get_uds_error_desc(error_code)
                        
                        errors.append({
                            'id': msg['id'],
                            'type': 'UDS_NRC',
                            'description': f'UDS否定响应: 服务0x{failed_service:02X}, 错误码0x{error_code:02X} ({error_desc})',
                            'severity': 'WARNING' if error_code in [0x78] else 'ERROR',
                            'timestamp': msg['timestamp']
                        })
            else:
                if data_bytes and data_bytes[1] not in uds_services:
                    errors.append({
                        'id': msg['id'],
                        'type': 'UDS_NRC',
                        'description': f'UDS无此服务代码: 服务0x{data_bytes[1]:02X},',
                        'severity': 'ERROR',
                        'timestamp': msg['timestamp']
                    })
            
        return errors
    
    def _get_uds_error_desc(self, error_code):
        """获取UDS错误码描述"""
        error_descriptions = {
            0x11: '服务不支持',
            0x12: '子功能不支持',
            0x13: '消息长度错误',
            0x22: '条件不满足',
            0x31: '请求超出范围',
            0x33: '安全访问被拒',
            0x35: '密钥无效',
            0x36: '尝试次数超限',
            0x78: '响应超时',
        }
        
        return error_descriptions.get(error_code, f'未知错误(0x{error_code:02X})')
    
    def _update_message_status(self, messages, errors):
        """更新消息状态"""
        # 为每条消息标记是否有错误
        #error_ids = {error['id'] for error in errors}
        i = 0
        for msg in messages:
            #if msg['id'] in error_ids:
            if 'OK' == errors[0][i]['type']:
                msg['note'] = '正常'
            elif errors[0][i]['severity'] == 'WARNING':
                msg['is_warning'] = True
                msg['note'] = '警告' + errors[0][i]['description']
            elif errors[0][i]['severity'] == 'PROBLEM':
                msg['is_problem'] = True
                msg['note'] = '问题' + errors[0][i]['description']
            else:
                msg['is_error'] = True
                msg['note'] = '出错' + errors[0][i]['description']

    def _calculate_statistics(self, messages, errors):
        """计算统计信息"""
        if not messages:
            return {}
        
        # 基本统计
        total_messages = len(messages)
        error_messages = sum(1 for msg in messages if msg.get('is_error', False))
        
        # ID统计
        unique_ids = len(set(msg['id'] for msg in messages))
        
        # 时间统计
        if len(messages) >= 2:
            timestamps = [msg['timestamp'] for msg in messages]
            time_range = max(timestamps) - min(timestamps) if timestamps else 0
            avg_period_ms = (time_range / max(total_messages - 1, 1)) * 1000
        else:
            avg_period_ms = 0
        
        # 错误分布
        error_distribution = {}
        for error in errors[0]:
            etype = error['type']
            error_distribution[etype] = error_distribution.get(etype, 0) + 1
        
        return {
            'total_messages': total_messages,
            'error_messages': error_messages,
            'unique_ids': unique_ids,
            'avg_period_ms': avg_period_ms,
            'error_distribution': error_distribution,
            'time_range_seconds': time_range if 'time_range' in locals() else 0
        }
    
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