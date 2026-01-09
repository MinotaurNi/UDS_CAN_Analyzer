# utils/data_cleaner.py
import numpy as np
from typing import List, Dict, Any

class DataCleaner:
    """数据清洗工具"""
    
    @staticmethod
    def clean_messages(messages: List[Dict]) -> List[Dict]:
        """清洗报文数据"""
        cleaned_messages = []
        
        for msg in messages:
            try:
                cleaned_msg = DataCleaner._clean_message(msg)
                cleaned_messages.append(cleaned_msg)
            except Exception as e:
                print(f"清洗报文时出错: {e}")
                continue
                
        return cleaned_messages
    
    @staticmethod
    def _clean_message(msg: Dict) -> Dict:
        """清洗单个报文"""
        cleaned_msg = msg.copy()
        
        # 清理时间戳
        timestamp = msg.get('timestamp')
        if timestamp is not None:
            if isinstance(timestamp, str):
                timestamp = DataCleaner._clean_timestamp(timestamp)
            cleaned_msg['timestamp'] = float(timestamp)
        
        # 清理ID
        msg_id = msg.get('id')
        if msg_id is not None:
            if isinstance(msg_id, str):
                msg_id = DataCleaner._clean_id(msg_id)
            cleaned_msg['id'] = int(msg_id)
        
        # 清理DLC
        dlc = msg.get('dlc')
        if dlc is not None:
            if isinstance(dlc, str):
                cleaned_msg['dlc'] = int(dlc)
        
        # 清理周期
        period = msg.get('period')
        if period is not None:
            if isinstance(period, str):
                cleaned_msg['period'] = float(period)
        
        return cleaned_msg
    
    @staticmethod
    def _clean_timestamp(timestamp_str: str) -> float:
        """清理时间戳字符串"""
        # 移除空格和特殊字符
        timestamp_str = timestamp_str.strip()
        
        # 处理逗号分隔的小数
        timestamp_str = timestamp_str.replace(',', '.')
        
        # 处理科学计数法
        if 'e' in timestamp_str.lower():
            return float(timestamp_str)
        
        # 处理冒号分隔的时间
        if ':' in timestamp_str:
            parts = timestamp_str.split(':')
            total_seconds = 0
            multiplier = 1
            for part in reversed(parts):
                total_seconds += float(part) * multiplier
                multiplier *= 60
            return total_seconds
        
        # 默认转换为浮点数
        return float(timestamp_str)
    
    @staticmethod
    def _clean_id(id_str: str) -> int:
        """清理ID字符串"""
        id_str = id_str.strip().lower()
        
        # 处理十六进制
        if id_str.startswith('0x'):
            return int(id_str, 16)
        
        # 处理十进制
        return int(id_str)