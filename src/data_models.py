"""
CSSD Risk Forecaster - Data Models
Pydantic models for surgery scheduling, package status, and processing statistics.
"""
from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator


class PackageStatus(str, Enum):
    """器械包状态枚举"""
    PENDING = "pending"           # 待处理
    IN_PROCESSING = "in_processing"  # 处理中
    PROCESSED = "processed"       # 已处理
    IN_TRANSPORT = "in_transport" # 运输中
    DELIVERED = "delivered"       # 已送达
    URGENT = "urgent"             # 加急


class SurgeryPriority(str, Enum):
    """手术优先级枚举"""
    ROUTINE = "routine"           # 常规
    URGENT = "urgent"             # 紧急
    EMERGENCY = "emergency"       # 急诊
    IMPLANT = "implant"           # 植入物手术


class Surgery(BaseModel):
    """手术排班数据模型"""
    surgery_id: str = Field(..., description="手术唯一标识", min_length=1)
    surgery_room: str = Field(..., description="手术间编号", min_length=1)
    surgery_name: str = Field(..., description="手术名称")
    scheduled_time: datetime = Field(..., description="计划开台时间")
    estimated_duration: int = Field(..., gt=0, description="预计手术时长（分钟）")
    priority: SurgeryPriority = Field(default=SurgeryPriority.ROUTINE, description="手术优先级")
    surgeon: Optional[str] = Field(None, description="主刀医生")
    notes: Optional[str] = Field(None, description="备注")

    @field_validator('surgery_id')
    @classmethod
    def validate_surgery_id(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError('手术ID不能为空')
        return v.strip()

    @field_validator('surgery_room')
    @classmethod
    def validate_surgery_room(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError('手术间编号不能为空')
        return v.strip()


class SurgeryPackage(BaseModel):
    """器械包数据模型"""
    package_id: str = Field(..., description="器械包唯一标识", min_length=1)
    surgery_id: str = Field(..., description="关联的手术ID")
    package_type: str = Field(..., description="器械包类型（如：普外、骨科等）")
    status: PackageStatus = Field(default=PackageStatus.PENDING, description="当前状态")
    submitted_time: datetime = Field(..., description="提交到CSSD的时间")
    estimated_processing_time: int = Field(..., gt=0, description="预计处理时长（分钟）")
    current_location: str = Field(default="CSSD", description="当前位置")
    priority: SurgeryPriority = Field(default=SurgeryPriority.ROUTINE, description="器械包优先级")
    notes: Optional[str] = Field(None, description="备注")

    @field_validator('package_id')
    @classmethod
    def validate_package_id(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError('器械包ID不能为空')
        return v.strip()

    @field_validator('estimated_processing_time')
    @classmethod
    def validate_processing_time(cls, v: int) -> int:
        if v <= 0:
            raise ValueError('处理时长必须大于0')
        if v > 480:  # 超过8小时需要审核
            import warnings
            warnings.warn(f'处理时长{v}分钟超过8小时，请确认数据正确')
        return v


class ProcessingStats(BaseModel):
    """历史处理统计数据模型"""
    package_type: str = Field(..., description="器械包类型")
    avg_processing_time: float = Field(..., ge=0, description="平均处理时长（分钟）")
    std_processing_time: float = Field(..., ge=0, description="处理时长标准差（分钟）")
    min_processing_time: int = Field(..., ge=0, description="最短处理时长（分钟）")
    max_processing_time: int = Field(..., ge=0, description="最长处理时长（分钟）")
    sample_count: int = Field(..., ge=0, description="样本数量")
    recorded_date: datetime = Field(default_factory=datetime.now, description="记录日期")


class RiskAssessment(BaseModel):
    """风险评估结果模型（内部使用）"""
    package_id: str
    surgery_id: str
    surgery_room: str
    risk_level: str  # high, medium, low
    probability: float  # 0.0 ~ 1.0
    estimated_delivery_time: Optional[datetime] = None
    buffer_time: int = 0  # 分钟
    recommendation: str
    factors: List[str] = Field(default_factory=list)


class SimulatorConfig(BaseModel):
    """仿真配置模型"""
    num_sterilizers: int = Field(default=2, ge=1, le=10, description="灭菌炉数量")
    service_rate: float = Field(default=6.0, gt=0, description="服务率（包/小时）")
    arrival_rate: float = Field(default=4.0, gt=0, description="到达率（包/小时）")
    transport_time: int = Field(default=15, ge=0, description="运输时间（分钟）")
    buffer_time: int = Field(default=30, ge=0, description="缓冲时间（分钟）")
    simulation_runs: int = Field(default=100, ge=10, le=10000, description="蒙特卡洛仿真次数")
    random_seed: Optional[int] = Field(None, description="随机种子（可选）")

    @field_validator('service_rate', 'arrival_rate')
    @classmethod
    def validate_rates(cls, v: float) -> float:
        if v <= 0:
            raise ValueError('比率必须大于0')
        return v