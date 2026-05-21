"""
CSSD Risk Forecaster - CSV Data Loader
Handles loading and validation of surgery schedules, package status, and historical data.
"""
import csv
import json
import logging
import importlib
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional, Any

# Handle both package and direct execution contexts
try:
    from .data_models import (
        Surgery, SurgeryPackage, ProcessingStats,
        PackageStatus, SurgeryPriority, RiskAssessment
    )
except ImportError:
    # Fallback for direct execution or testing
    from data_models import (
        Surgery, SurgeryPackage, ProcessingStats,
        PackageStatus, SurgeryPriority, RiskAssessment
    )


logger = logging.getLogger(__name__)


class DataLoadError(Exception):
    """数据加载异常"""
    pass


class CSVLoader:
    """CSV数据加载器"""

    def __init__(self, warn_on_missing: bool = True, strict_mode: bool = False):
        self.warn_on_missing = warn_on_missing
        self.strict_mode = strict_mode
        self._warnings: List[str] = []

    def clear_warnings(self):
        """清除警告列表"""
        self._warnings = []

    def add_warning(self, msg: str):
        """添加警告"""
        if self.warn_on_missing:
            logger.warning(msg)
            self._warnings.append(msg)

    def get_warnings(self) -> List[str]:
        """获取所有警告"""
        return self._warnings.copy()

    def parse_datetime(self, value: str) -> datetime:
        """解析日期时间字符串"""
        if not value or not value.strip():
            raise DataLoadError(f"日期时间字段不能为空: {value}")

        value = value.strip()
        # 尝试多种格式
        formats = [
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%dT%H:%M:%S.%f",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d %H:%M",
        ]

        for fmt in formats:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue

        # 尝试纯日期
        for fmt in ["%Y-%m-%d", "%Y/%m/%d"]:
            try:
                dt = datetime.strptime(value, fmt)
                # 默认时间设为 08:00:00
                return dt.replace(hour=8, minute=0, second=0)
            except ValueError:
                continue

        raise DataLoadError(f"无法解析日期时间: {value}")

    def parse_priority(self, value: str, default: SurgeryPriority = SurgeryPriority.ROUTINE) -> SurgeryPriority:
        """解析优先级字符串"""
        if not value or not value.strip():
            return default

        value = value.strip().lower()
        mapping = {
            'routine': SurgeryPriority.ROUTINE,
            '常规': SurgeryPriority.ROUTINE,
            'urgent': SurgeryPriority.URGENT,
            '紧急': SurgeryPriority.URGENT,
            'emergency': SurgeryPriority.EMERGENCY,
            '急诊': SurgeryPriority.EMERGENCY,
            'implant': SurgeryPriority.IMPLANT,
            '植入物': SurgeryPriority.IMPLANT,
        }

        if value in mapping:
            return mapping[value]

        self.add_warning(f"未知的优先级值: {value}，使用默认值: {default}")
        return default

    def parse_package_status(self, value: str, default: PackageStatus = PackageStatus.PENDING) -> PackageStatus:
        """解析器械包状态字符串"""
        if not value or not value.strip():
            return default

        value = value.strip().lower()
        mapping = {
            'pending': PackageStatus.PENDING,
            '待处理': PackageStatus.PENDING,
            'in_processing': PackageStatus.IN_PROCESSING,
            '处理中': PackageStatus.IN_PROCESSING,
            'processed': PackageStatus.PROCESSED,
            '已处理': PackageStatus.PROCESSED,
            'in_transport': PackageStatus.IN_TRANSPORT,
            '运输中': PackageStatus.IN_TRANSPORT,
            'delivered': PackageStatus.DELIVERED,
            '已送达': PackageStatus.DELIVERED,
            'urgent': PackageStatus.URGENT,
            '加急': PackageStatus.URGENT,
        }

        if value in mapping:
            return mapping[value]

        self.add_warning(f"未知的包状态值: {value}，使用默认值: {default}")
        return default

    def load_surgeries(self, csv_path: str) -> List[Surgery]:
        """
        加载手术排班CSV

        CSV格式:
        surgery_id,surgery_room,surgery_name,scheduled_time,estimated_duration,priority,surgeon,notes
        """
        path = Path(csv_path)
        if not path.exists():
            raise DataLoadError(f"手术排班CSV文件不存在: {csv_path}")

        surgeries = []
        errors = []

        with open(path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row_num, row in enumerate(reader, start=2):  # start=2 因为第一行是表头
                try:
                    # 处理可能的空行
                    if not row or not any(row.values()):
                        continue

                    # 解析必需字段
                    surgery_id = row.get('surgery_id', '').strip()
                    surgery_room = row.get('surgery_room', '').strip()
                    surgery_name = row.get('surgery_name', '').strip()
                    scheduled_time_str = row.get('scheduled_time', '').strip()
                    estimated_duration_str = row.get('estimated_duration', '').strip()
                    priority_str = row.get('priority', '').strip()
                    surgeon = row.get('surgeon', '').strip() or None
                    notes = row.get('notes', '').strip() or None

                    if not surgery_id:
                        errors.append(f"行{row_num}: 缺少surgery_id")
                        continue

                    if not surgery_room:
                        errors.append(f"行{row_num}: 缺少surgery_room")
                        continue

                    if not scheduled_time_str:
                        errors.append(f"行{row_num}: 缺少scheduled_time")
                        continue

                    if not estimated_duration_str:
                        errors.append(f"行{row_num}: 缺少estimated_duration")
                        continue

                    # 解析时间
                    scheduled_time = self.parse_datetime(scheduled_time_str)

                    # 解析时长
                    try:
                        estimated_duration = int(estimated_duration_str)
                        if estimated_duration <= 0:
                            errors.append(f"行{row_num}: estimated_duration必须大于0")
                            continue
                    except ValueError:
                        errors.append(f"行{row_num}: estimated_duration不是有效整数: {estimated_duration_str}")
                        continue

                    # 解析优先级
                    priority = self.parse_priority(priority_str)

                    surgery = Surgery(
                        surgery_id=surgery_id,
                        surgery_room=surgery_room,
                        surgery_name=surgery_name or f"手术-{surgery_id}",
                        scheduled_time=scheduled_time,
                        estimated_duration=estimated_duration,
                        priority=priority,
                        surgeon=surgeon,
                        notes=notes
                    )
                    surgeries.append(surgery)

                except Exception as e:
                    errors.append(f"行{row_num}: 解析错误: {str(e)}")

        if errors:
            error_msg = f"加载手术排班时出现 {len(errors)} 个错误:\n" + "\n".join(errors[:10])
            if len(errors) > 10:
                error_msg += f"\n... 还有 {len(errors) - 10} 个错误"
            if self.strict_mode:
                raise DataLoadError(error_msg)
            else:
                logger.warning(error_msg)

        logger.info(f"成功加载 {len(surgeries)} 条手术排班记录")
        return surgeries

    def load_packages(self, csv_path: str) -> List[SurgeryPackage]:
        """
        加载器械包状态CSV

        CSV格式:
        package_id,surgery_id,package_type,status,submitted_time,estimated_processing_time,current_location,priority,notes
        """
        path = Path(csv_path)
        if not path.exists():
            raise DataLoadError(f"器械包状态CSV文件不存在: {csv_path}")

        packages = []
        errors = []

        with open(path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row_num, row in enumerate(reader, start=2):
                try:
                    if not row or not any(row.values()):
                        continue

                    package_id = row.get('package_id', '').strip()
                    surgery_id = row.get('surgery_id', '').strip()
                    package_type = row.get('package_type', '').strip()
                    status_str = row.get('status', '').strip()
                    submitted_time_str = row.get('submitted_time', '').strip()
                    processing_time_str = row.get('estimated_processing_time', '').strip()
                    current_location = row.get('current_location', '').strip() or "CSSD"
                    priority_str = row.get('priority', '').strip()
                    notes = row.get('notes', '').strip() or None

                    if not package_id:
                        errors.append(f"行{row_num}: 缺少package_id")
                        continue

                    if not surgery_id:
                        errors.append(f"行{row_num}: 缺少surgery_id")
                        continue

                    if not submitted_time_str:
                        errors.append(f"行{row_num}: 缺少submitted_time")
                        continue

                    if not processing_time_str:
                        errors.append(f"行{row_num}: 缺少estimated_processing_time")
                        continue

                    # 解析时间
                    submitted_time = self.parse_datetime(submitted_time_str)

                    # 解析处理时长
                    try:
                        processing_time = int(processing_time_str)
                        if processing_time <= 0:
                            errors.append(f"行{row_num}: estimated_processing_time必须大于0")
                            continue
                    except ValueError:
                        errors.append(f"行{row_num}: estimated_processing_time不是有效整数: {processing_time_str}")
                        continue

                    # 解析状态和优先级
                    status = self.parse_package_status(status_str)
                    priority = self.parse_priority(priority_str)

                    package = SurgeryPackage(
                        package_id=package_id,
                        surgery_id=surgery_id,
                        package_type=package_type or "通用",
                        status=status,
                        submitted_time=submitted_time,
                        estimated_processing_time=processing_time,
                        current_location=current_location,
                        priority=priority,
                        notes=notes
                    )
                    packages.append(package)

                except Exception as e:
                    errors.append(f"行{row_num}: 解析错误: {str(e)}")

        if errors:
            error_msg = f"加载器械包时出现 {len(errors)} 个错误:\n" + "\n".join(errors[:10])
            if len(errors) > 10:
                error_msg += f"\n... 还有 {len(errors) - 10} 个错误"
            if self.strict_mode:
                raise DataLoadError(error_msg)
            else:
                logger.warning(error_msg)

        logger.info(f"成功加载 {len(packages)} 条器械包记录")
        return packages

    def load_processing_stats(self, csv_path: str) -> List[ProcessingStats]:
        """
        加载历史处理统计数据CSV

        CSV格式:
        package_type,avg_processing_time,std_processing_time,min_processing_time,max_processing_time,sample_count,recorded_date
        """
        path = Path(csv_path)
        if not path.exists():
            self.add_warning(f"历史处理统计数据文件不存在: {csv_path}，将使用默认配置")
            return []

        stats = []
        errors = []

        with open(path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row_num, row in enumerate(reader, start=2):
                try:
                    if not row or not any(row.values()):
                        continue

                    package_type = row.get('package_type', '').strip()
                    avg_str = row.get('avg_processing_time', '').strip()
                    std_str = row.get('std_processing_time', '').strip()
                    min_str = row.get('min_processing_time', '').strip()
                    max_str = row.get('max_processing_time', '').strip()
                    count_str = row.get('sample_count', '').strip()
                    date_str = row.get('recorded_date', '').strip()

                    if not package_type:
                        errors.append(f"行{row_num}: 缺少package_type")
                        continue

                    if not avg_str:
                        errors.append(f"行{row_num}: 缺少avg_processing_time")
                        continue

                    try:
                        avg = float(avg_str)
                        std = float(std_str) if std_str else 0.0
                        min_t = int(min_str) if min_str else 0
                        max_t = int(max_str) if max_str else int(avg)
                        count = int(count_str) if count_str else 0
                    except ValueError as e:
                        errors.append(f"行{row_num}: 数值解析错误: {str(e)}")
                        continue

                    recorded_date = datetime.now()
                    if date_str:
                        try:
                            recorded_date = self.parse_datetime(date_str)
                        except DataLoadError:
                            pass

                    stat = ProcessingStats(
                        package_type=package_type,
                        avg_processing_time=avg,
                        std_processing_time=std,
                        min_processing_time=min_t,
                        max_processing_time=max_t,
                        sample_count=count,
                        recorded_date=recorded_date
                    )
                    stats.append(stat)

                except Exception as e:
                    errors.append(f"行{row_num}: 解析错误: {str(e)}")

        if errors:
            self.add_warning(f"加载历史处理数据时出现 {len(errors)} 个错误")

        logger.info(f"成功加载 {len(stats)} 条历史处理统计记录")
        return stats

    def load_json(self, json_path: str) -> Dict[str, Any]:
        """加载JSON格式数据（手动录入降级路径）"""
        path = Path(json_path)
        if not path.exists():
            raise DataLoadError(f"JSON文件不存在: {json_path}")

        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            logger.info(f"成功加载JSON数据: {json_path}")
            return data
        except json.JSONDecodeError as e:
            raise DataLoadError(f"JSON解析错误: {str(e)}")


class DataFrameLoader(CSVLoader):
    """DataFrame加载器 - 支持直接加载pandas DataFrame"""

    def _parse_csv(self, csv_content: str, data_type: str):
        """解析CSV内容为DataFrame"""
        import pandas as pd
        from io import StringIO
        try:
            df = pd.read_csv(StringIO(csv_content), encoding='utf-8-sig')
        except UnicodeDecodeError:
            df = pd.read_csv(StringIO(csv_content), encoding='gbk')

        if df is None or df.empty:
            raise DataLoadError(f"{data_type}数据为空")
        return df

    def dataframes_to_surgeries(self, df) -> List[Surgery]:
        """将DataFrame转换为Surgery对象列表"""
        import pandas as pd
        surgeries = []
        for _, row in df.iterrows():
            try:
                if hasattr(row['scheduled_time'], 'to_pydatetime'):
                    scheduled_time = row['scheduled_time'].to_pydatetime()
                else:
                    scheduled_time = self.parse_datetime(str(row['scheduled_time']))

                surgery = Surgery(
                    surgery_id=str(row['surgery_id']),
                    surgery_room=str(row['surgery_room']),
                    surgery_name=str(row.get('surgery_name', f"手术-{row['surgery_id']}")),
                    scheduled_time=scheduled_time,
                    estimated_duration=int(row['estimated_duration']),
                    priority=self.parse_priority(str(row.get('priority', 'routine'))),
                    surgeon=str(row['surgeon']) if pd.notna(row.get('surgeon')) else None,
                    notes=str(row['notes']) if pd.notna(row.get('notes')) else None
                )
                surgeries.append(surgery)
            except Exception as e:
                logger.warning(f"转换手术数据行失败: {e}")
                continue
        return surgeries

    def dataframes_to_packages(self, df) -> List[SurgeryPackage]:
        """将DataFrame转换为SurgeryPackage对象列表"""
        import pandas as pd
        packages = []
        for _, row in df.iterrows():
            try:
                if hasattr(row['submitted_time'], 'to_pydatetime'):
                    submitted_time = row['submitted_time'].to_pydatetime()
                else:
                    submitted_time = self.parse_datetime(str(row['submitted_time']))

                package = SurgeryPackage(
                    package_id=str(row['package_id']),
                    surgery_id=str(row['surgery_id']),
                    package_type=str(row.get('package_type', '通用')),
                    status=self.parse_package_status(str(row.get('status', 'pending'))),
                    submitted_time=submitted_time,
                    estimated_processing_time=int(row['estimated_processing_time']),
                    current_location=str(row.get('current_location', 'CSSD')),
                    priority=self.parse_priority(str(row.get('priority', 'routine'))),
                    notes=str(row['notes']) if pd.notna(row.get('notes')) else None
                )
                packages.append(package)
            except Exception as e:
                logger.warning(f"转换器械包数据行失败: {e}")
                continue
        return packages


def load_surgeries_from_csv(csv_path: str) -> List[Surgery]:
    """便捷函数：加载手术排班"""
    loader = CSVLoader()
    return loader.load_surgeries(csv_path)


def load_packages_from_csv(csv_path: str) -> List[SurgeryPackage]:
    """便捷函数：加载器械包"""
    loader = CSVLoader()
    return loader.load_packages(csv_path)


def load_processing_stats_from_csv(csv_path: str) -> List[ProcessingStats]:
    """便捷函数：加载历史统计"""
    loader = CSVLoader()
    return loader.load_processing_stats(csv_path)


def load_data_from_json(json_path: str) -> Dict[str, Any]:
    """便捷函数：加载JSON数据"""
    loader = CSVLoader()
    return loader.load_json(json_path)