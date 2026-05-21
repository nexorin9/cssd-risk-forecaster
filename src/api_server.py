"""
CSSD Risk Forecaster - FastAPI Server
REST API for risk assessment of surgery instrument packages.
"""
import logging
import importlib
import sys
from typing import Optional, List, Dict
from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile, File, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# Handle both package and direct execution
try:
    from .data_models import RiskAssessment, SurgeryPriority, PackageStatus
    from .data_loader import CSVLoader, DataFrameLoader
    from .simulator import create_simulator, run_simulation, SimulatorConfig, SimulationResult
    from .risk_engine import RiskEngine, RiskLevel
except ImportError:
    # For direct execution or testing
    from data_models import RiskAssessment, SurgeryPriority, PackageStatus
    from data_loader import CSVLoader, DataFrameLoader
    from simulator import create_simulator, run_simulation, SimulatorConfig, SimulationResult
    from risk_engine import RiskEngine, RiskLevel

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize FastAPI app
app = FastAPI(
    title="CSSD Risk Forecaster API",
    description="手术器械包到位风险预测API - 基于排队论仿真的手术器械包风险预警系统",
    version="1.0.0"
)

# Global instances
csv_loader = DataFrameLoader()
risk_engine = RiskEngine()

# Request/Response models
class RiskAssessmentRequest(BaseModel):
    """风险评估请求模型（JSON格式）"""
    surgeries_csv: Optional[str] = Field(None, description="手术排班CSV内容")
    packages_csv: Optional[str] = Field(None, description="器械包状态CSV内容")
    config: Optional[dict] = Field(None, description="仿真配置")


class RiskItem(BaseModel):
    """风险项响应模型"""
    package_id: str
    surgery_id: str
    surgery_room: str
    risk_level: str
    probability: float
    estimated_delivery_time: Optional[str] = None
    buffer_time: int
    recommendation: str
    factors: List[str]


class RiskAssessmentResponse(BaseModel):
    """风险评估响应模型"""
    total: int
    high_risk: int
    medium_risk: int
    low_risk: int
    risks: List[RiskItem]
    simulation_time_ms: float


class SurgeryRiskResponse(BaseModel):
    """单个手术风险响应模型"""
    surgery_id: str
    surgery_room: str
    risks: List[RiskItem]


class HealthResponse(BaseModel):
    """健康检查响应模型"""
    status: str
    simulator: str
    risk_engine: str
    version: str


class ErrorResponse(BaseModel):
    """错误响应模型"""
    error: str
    detail: Optional[str] = None


@app.get("/api/health", response_model=HealthResponse, tags=["System"])
async def health_check():
    """健康检查端点"""
    return HealthResponse(
        status="healthy",
        simulator="available",
        risk_engine="available",
        version="1.0.0"
    )


@app.post("/api/risk-assessment", response_model=RiskAssessmentResponse, tags=["Risk Assessment"])
async def risk_assessment(
    surgeries: UploadFile = File(..., description="手术排班CSV文件"),
    packages: UploadFile = File(..., description="器械包状态CSV文件"),
    num_sterilizers: int = Query(2, ge=1, le=10, description="灭菌炉数量"),
    service_rate: float = Query(6.0, gt=0, description="服务率（包/小时）"),
    simulation_runs: int = Query(100, ge=10, le=1000, description="仿真次数")
):
    """
    风险评估端点：接受手术排班CSV和器械包状态CSV，返回风险预警列表

    - **surgeries**: 手术排班CSV文件
    - **packages**: 器械包状态CSV文件
    - **num_sterilizers**: 灭菌炉数量（默认2）
    - **service_rate**: 服务率（默认6.0包/小时）
    - **simulation_runs**: 蒙特卡洛仿真次数（默认100）
    """
    import time
    start_time = time.time()

    try:
        # Read CSV content
        surgeries_content = await surgeries.read()
        packages_content = await packages.read()

        # Decode content
        try:
            surgeries_text = surgeries_content.decode('utf-8')
            packages_text = packages_content.decode('utf-8')
        except UnicodeDecodeError:
            try:
                surgeries_text = surgeries_content.decode('gbk')
                packages_text = packages_content.decode('gbk')
            except UnicodeDecodeError:
                raise HTTPException(
                    status_code=400,
                    detail="CSV文件编码错误，请使用UTF-8或GBK编码"
                )

        # Parse CSV data into DataFrames
        import pandas as pd
        from io import StringIO
        try:
            surgeries_df = pd.read_csv(StringIO(surgeries_text), encoding='utf-8-sig')
            packages_df = pd.read_csv(StringIO(packages_text), encoding='utf-8-sig')
        except UnicodeDecodeError:
            surgeries_df = pd.read_csv(StringIO(surgeries_text), encoding='gbk')
            packages_df = pd.read_csv(StringIO(packages_text), encoding='gbk')

        if surgeries_df is None or surgeries_df.empty:
            raise HTTPException(status_code=400, detail="手术排班数据为空或格式错误")
        if packages_df is None or packages_df.empty:
            raise HTTPException(status_code=400, detail="器械包数据为空或格式错误")

        # Create simulator config
        config = SimulatorConfig(
            num_sterilizers=num_sterilizers,
            service_rate=service_rate,
            simulation_runs=simulation_runs
        )

        # Build simulation inputs from DataFrames
        surgeries = csv_loader.dataframes_to_surgeries(surgeries_df)
        packages = csv_loader.dataframes_to_packages(packages_df)

        # Run simulation
        simulator = create_simulator(config)
        simulation_results = simulator.simulate(surgeries, packages)

        # Build input dictionaries for risk engine
        priorities: Dict[str, SurgeryPriority] = {
            row['package_id']: csv_loader.parse_priority(row.get('priority', 'routine'))
            for _, row in packages_df.iterrows()
        }
        package_statuses: Dict[str, PackageStatus] = {
            row['package_id']: csv_loader.parse_package_status(row.get('status', 'pending'))
            for _, row in packages_df.iterrows()
        }
        # Calculate buffer times from simulation results or use default
        buffer_times: Dict[str, int] = {}
        for result in simulation_results:
            buffer_times[result.package_id] = config.buffer_time

        # Assess risks
        risk_results = risk_engine.assess_batch(
            simulation_results=simulation_results,
            priorities=priorities,
            package_statuses=package_statuses,
            buffer_times=buffer_times
        )

        # Build response
        risks = []
        high_risk_count = 0
        medium_risk_count = 0
        low_risk_count = 0

        for result in risk_results:
            # Get estimated delivery time from raw simulation result if available
            delivery_time = None
            if hasattr(result, 'raw_simulation_result') and result.raw_simulation_result and hasattr(result.raw_simulation_result, 'estimated_delivery_time'):
                delivery_time = result.raw_simulation_result.estimated_delivery_time

            risk_item = RiskItem(
                package_id=result.package_id,
                surgery_id=result.surgery_id,
                surgery_room=result.surgery_room,
                risk_level=result.risk_level.value if hasattr(result.risk_level, 'value') else str(result.risk_level),
                probability=result.probability,
                estimated_delivery_time=delivery_time.isoformat() if delivery_time else None,
                buffer_time=result.buffer_time,
                recommendation=result.recommendation,
                factors=result.factors
            )
            risks.append(risk_item)

            if result.risk_level == RiskLevel.HIGH.value:
                high_risk_count += 1
            elif result.risk_level == RiskLevel.MEDIUM.value:
                medium_risk_count += 1
            else:
                low_risk_count += 1

        elapsed_time = (time.time() - start_time) * 1000

        return RiskAssessmentResponse(
            total=len(risks),
            high_risk=high_risk_count,
            medium_risk=medium_risk_count,
            low_risk=low_risk_count,
            risks=risks,
            simulation_time_ms=round(elapsed_time, 2)
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Risk assessment error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"风险评估过程出错: {str(e)}")


@app.post("/api/surgeries/{surgery_id}/risk", response_model=SurgeryRiskResponse, tags=["Risk Assessment"])
async def get_surgery_risk(
    surgery_id: str,
    surgeries: UploadFile = File(..., description="手术排班CSV文件"),
    packages: UploadFile = File(..., description="器械包状态CSV文件"),
    num_sterilizers: int = Query(2, ge=1, le=10),
    service_rate: float = Query(6.0, gt=0),
    simulation_runs: int = Query(100, ge=10, le=1000)
):
    """查询单个手术的风险详情"""
    import time
    start_time = time.time()

    try:
        # Read and parse CSV files
        surgeries_content = await surgeries.read()
        packages_content = await packages.read()

        try:
            surgeries_text = surgeries_content.decode('utf-8')
            packages_text = packages_content.decode('utf-8')
        except UnicodeDecodeError:
            try:
                surgeries_text = surgeries_content.decode('gbk')
                packages_text = packages_content.decode('gbk')
            except UnicodeDecodeError:
                raise HTTPException(status_code=400, detail="CSV文件编码错误")

        import pandas as pd
        from io import StringIO
        try:
            surgeries_df = pd.read_csv(StringIO(surgeries_text), encoding='utf-8-sig')
            packages_df = pd.read_csv(StringIO(packages_text), encoding='utf-8-sig')
        except UnicodeDecodeError:
            surgeries_df = pd.read_csv(StringIO(surgeries_text), encoding='gbk')
            packages_df = pd.read_csv(StringIO(packages_text), encoding='gbk')

        if surgeries_df is None or packages_df is None or surgeries_df.empty or packages_df.empty:
            raise HTTPException(status_code=400, detail="CSV数据解析失败")

        # Find surgery info
        surgery_row = surgeries_df[surgeries_df['surgery_id'] == surgery_id]
        if surgery_row.empty:
            raise HTTPException(status_code=404, detail=f"未找到手术ID: {surgery_id}")

        surgery_room = surgery_row.iloc[0]['surgery_room']

        # Build simulation inputs from DataFrames
        surgeries_list = csv_loader.dataframes_to_surgeries(surgeries_df)
        packages_list = csv_loader.dataframes_to_packages(packages_df)
        surgery_packages_df = packages_df[packages_df['surgery_id'] == surgery_id]

        # Run simulation
        config = SimulatorConfig(
            num_sterilizers=num_sterilizers,
            service_rate=service_rate,
            simulation_runs=simulation_runs
        )

        simulator = create_simulator(config)
        simulation_results = simulator.simulate(surgeries_list, packages_list)

        # Filter simulation results for this surgery
        surgery_sim_results = [r for r in simulation_results if r.surgery_id == surgery_id]

        # Build input dictionaries for risk engine
        priorities: Dict[str, SurgeryPriority] = {
            row['package_id']: csv_loader.parse_priority(row.get('priority', 'routine'))
            for _, row in packages_df.iterrows()
        }
        package_statuses: Dict[str, PackageStatus] = {
            row['package_id']: csv_loader.parse_package_status(row.get('status', 'pending'))
            for _, row in packages_df.iterrows()
        }
        buffer_times: Dict[str, int] = {
            result.package_id: config.buffer_time for result in simulation_results
        }

        # Assess risks for this surgery's packages
        risk_results = risk_engine.assess_batch(
            simulation_results=surgery_sim_results,
            priorities=priorities,
            package_statuses=package_statuses,
            buffer_times=buffer_times
        )

        # Build response
        risks = []
        for result in risk_results:
            # Get estimated delivery time from raw simulation result if available
            delivery_time = None
            if hasattr(result, 'raw_simulation_result') and result.raw_simulation_result and hasattr(result.raw_simulation_result, 'estimated_delivery_time'):
                delivery_time = result.raw_simulation_result.estimated_delivery_time

            risk_item = RiskItem(
                package_id=result.package_id,
                surgery_id=result.surgery_id,
                surgery_room=result.surgery_room,
                risk_level=result.risk_level.value if hasattr(result.risk_level, 'value') else str(result.risk_level),
                probability=result.probability,
                estimated_delivery_time=delivery_time.isoformat() if delivery_time else None,
                buffer_time=result.buffer_time,
                recommendation=result.recommendation,
                factors=result.factors
            )
            risks.append(risk_item)

        return SurgeryRiskResponse(
            surgery_id=surgery_id,
            surgery_room=surgery_room,
            risks=risks
        )

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get surgery risk error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"查询失败: {str(e)}")


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    """HTTP异常处理器"""
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            error=exc.detail if isinstance(exc.detail, str) else "Error",
            detail=str(exc.detail) if not isinstance(exc.detail, str) else None
        ).model_dump()
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    """通用异常处理器"""
    logger.error(f"Unhandled exception: {str(exc)}")
    return JSONResponse(
        status_code=500,
        content=ErrorResponse(
            error="Internal server error",
            detail=str(exc)
        ).model_dump()
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)