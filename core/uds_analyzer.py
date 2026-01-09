class UDSAnalyzer:
    """UDS日志分析器"""
    
    def parse_log(self, file_path):
        """解析UDS日志文件"""
        print(f"[UDSAnalyzer] 开始解析UDS日志: {file_path}")
        
        # UDS日志通常也使用CAN格式，所以重用CAN解析器
        from .can_parser import CANParser
        parser = CANParser()
        result = parser.parse_file(file_path)
        
        if 'messages' in result:
            # 对UDS消息进行额外分析
            messages = result['messages']
            uds_messages = []
            
            for msg in messages:
                # 标记UDS相关消息
                data_bytes = msg.get('data_bytes', [])
                if data_bytes:
                    # 检查是否为UDS服务
                    service_id = data_bytes[0] if data_bytes else 0
                    if self._is_uds_service(service_id):
                        msg['is_uds'] = True
                        msg['service_id'] = service_id
                        msg['service_name'] = self._get_service_name(service_id)
                
                uds_messages.append(msg)
            
            result['messages'] = uds_messages
            result['is_uds_log'] = True
        
        return result
    
    def _is_uds_service(self, service_id):
        """判断是否为UDS服务"""
        uds_services = [
            0x10,  # DiagnosticSessionControl
            0x11,  # ECUReset
            0x14,  # ClearDiagnosticInformation
            0x19,  # ReadDTCInformation
            0x22,  # ReadDataByIdentifier
            0x27,  # SecurityAccess
            0x28,  # CommunicationControl
            0x2E,  # WriteDataByIdentifier
            0x2F,  # InputOutputControlByIdentifier
            0x31,  # RoutineControl
            0x34,  # RequestDownload
            0x35,  # RequestUpload
            0x36,  # TransferData
            0x37,  # RequestTransferExit
            0x3D,  # WriteMemoryByAddress
            0x3E,  # TesterPresent
            0x85,  # ControlDTCSetting
        ]
        
        return service_id in uds_services
    
    def _get_service_name(self, service_id):
        """获取UDS服务名称"""
        service_names = {
            0x10: "DiagnosticSessionControl",
            0x11: "ECUReset",
            0x14: "ClearDiagnosticInformation",
            0x19: "ReadDTCInformation",
            0x22: "ReadDataByIdentifier",
            0x27: "SecurityAccess",
            0x28: "CommunicationControl",
            0x2E: "WriteDataByIdentifier",
            0x2F: "InputOutputControl",
            0x31: "RoutineControl",
            0x34: "RequestDownload",
            0x35: "RequestUpload",
            0x36: "TransferData",
            0x37: "RequestTransferExit",
            0x3E: "TesterPresent",
            0x85: "ControlDTCSetting",
        }
        
        return service_names.get(service_id, f"UnknownService(0x{service_id:02X})")