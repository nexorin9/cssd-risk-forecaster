"""
Tests for data_loader module
"""
import os
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

# Add src to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent / 'src'))

try:
    from data_loader import (
        CSVLoader, DataLoadError,
        load_surgeries_from_csv, load_packages_from_csv
    )
    from data_models import SurgeryPriority, PackageStatus
except ImportError:
    # Fallback for running as main module
    from src.data_loader import (
        CSVLoader, DataLoadError,
        load_surgeries_from_csv, load_packages_from_csv
    )
    from src.data_models import SurgeryPriority, PackageStatus


class TestCSVLoader:
    """Test CSVLoader class"""

    def setup_method(self):
        """Setup test fixtures"""
        self.loader = CSVLoader(warn_on_missing=True)

    def create_temp_csv(self, content: str, suffix: str = '.csv') -> str:
        """Create a temporary CSV file with given content"""
        fd, path = tempfile.mkstemp(suffix=suffix, text=True)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(content)
        return path

    def test_parse_datetime_formats(self):
        """Test various datetime formats parsing"""
        # Test format 1: YYYY-MM-DD HH:MM:SS
        result = self.loader.parse_datetime("2024-01-15 08:30:00")
        assert result == datetime(2024, 1, 15, 8, 30, 0)

        # Test format 2: YYYY-MM-DD HH:MM
        result = self.loader.parse_datetime("2024-01-15 14:30")
        assert result == datetime(2024, 1, 15, 14, 30, 0)

        # Test format 3: ISO format
        result = self.loader.parse_datetime("2024-01-15T08:30:00")
        assert result == datetime(2024, 1, 15, 8, 30, 0)

        # Test format 4: Chinese date format
        result = self.loader.parse_datetime("2024/01/15 08:30:00")
        assert result == datetime(2024, 1, 15, 8, 30, 0)

        # Test format 5: date only
        result = self.loader.parse_datetime("2024-01-15")
        assert result == datetime(2024, 1, 15, 8, 0, 0)

    def test_parse_datetime_invalid(self):
        """Test invalid datetime parsing"""
        with pytest.raises(DataLoadError):
            self.loader.parse_datetime("invalid date")

        with pytest.raises(DataLoadError):
            self.loader.parse_datetime("")

    def test_parse_priority(self):
        """Test priority parsing"""
        from data_models import SurgeryPriority

        assert self.loader.parse_priority("routine") == SurgeryPriority.ROUTINE
        assert self.loader.parse_priority("urgent") == SurgeryPriority.URGENT
        assert self.loader.parse_priority("emergency") == SurgeryPriority.EMERGENCY
        assert self.loader.parse_priority("implant") == SurgeryPriority.IMPLANT
        assert self.loader.parse_priority("常规") == SurgeryPriority.ROUTINE
        assert self.loader.parse_priority("未知值") == SurgeryPriority.ROUTINE  # default

    def test_parse_package_status(self):
        """Test package status parsing"""
        from data_models import PackageStatus

        assert self.loader.parse_package_status("pending") == PackageStatus.PENDING
        assert self.loader.parse_package_status("in_processing") == PackageStatus.IN_PROCESSING
        assert self.loader.parse_package_status("processed") == PackageStatus.PROCESSED
        assert self.loader.parse_package_status("in_transport") == PackageStatus.IN_TRANSPORT
        assert self.loader.parse_package_status("delivered") == PackageStatus.DELIVERED
        assert self.loader.parse_package_status("urgent") == PackageStatus.URGENT

    def test_load_surgeries_valid(self):
        """Test loading valid surgery CSV"""
        csv_content = """surgery_id,surgery_room,surgery_name,scheduled_time,estimated_duration,priority,surgeon,notes
S001,OR-1,阑尾切除术,2024-01-15 08:00:00,120,routine,张医生,腹腔镜
S002,OR-2,骨折复位术,2024-01-15 09:00:00,90,urgent,李医生,植入物
S003,OR-3,胆囊切除术,2024-01-15 10:00:00,150,emergency,王医生,
"""

        csv_path = self.create_temp_csv(csv_content)
        surgeries = self.loader.load_surgeries(csv_path)

        assert len(surgeries) == 3
        assert surgeries[0].surgery_id == "S001"
        assert surgeries[0].surgery_room == "OR-1"
        assert surgeries[0].scheduled_time == datetime(2024, 1, 15, 8, 0, 0)
        assert surgeries[0].estimated_duration == 120

        # Clean up
        os.unlink(csv_path)

    def test_load_surgeries_missing_fields(self):
        """Test loading CSV with missing fields"""
        csv_content = """surgery_id,surgery_room,surgery_name,scheduled_time,estimated_duration,priority,surgeon,notes
S001,OR-1,阑尾切除术,2024-01-15 08:00:00,120,routine,,
S002,,胆囊切除术,2024-01-15 10:00:00,150,emergency,,
"""

        csv_path = self.create_temp_csv(csv_content)
        surgeries = self.loader.load_surgeries(csv_path)

        # Second row has empty surgery_room, should be skipped
        assert len(surgeries) == 1
        assert surgeries[0].surgery_id == "S001"

        # Clean up
        os.unlink(csv_path)

    def test_load_surgeries_type_errors(self):
        """Test loading CSV with type errors"""
        csv_content = """surgery_id,surgery_room,surgery_name,scheduled_time,estimated_duration,priority,surgeon,notes
S001,OR-1,阑尾切除术,2024-01-15 08:00:00,invalid_duration,routine,,
S002,OR-2,胆囊切除术,2024-01-15 10:00:00,120,emergency,,
"""

        csv_path = self.create_temp_csv(csv_content)
        surgeries = self.loader.load_surgeries(csv_path)

        # First row has invalid duration, should be skipped
        assert len(surgeries) == 1
        assert surgeries[0].surgery_id == "S002"

        # Clean up
        os.unlink(csv_path)

    def test_load_packages_valid(self):
        """Test loading valid package CSV"""
        csv_content = """package_id,surgery_id,package_type,status,submitted_time,estimated_processing_time,current_location,priority,notes
P001,S001,普外器械包,in_processing,2024-01-14 14:00:00,240,CSSD,urgent,
P002,S001,骨科器械包,pending,2024-01-14 15:00:00,360,CSSD,routine,
P003,S002,植入物器械包,processed,2024-01-14 16:00:00,180,OR-2,emergency,
"""

        csv_path = self.create_temp_csv(csv_content)
        packages = self.loader.load_packages(csv_path)

        assert len(packages) == 3
        assert packages[0].package_id == "P001"
        assert packages[0].surgery_id == "S001"
        assert packages[1].status.value == "pending"

        # Clean up
        os.unlink(csv_path)

    def test_load_packages_empty_csv(self):
        """Test loading empty CSV"""
        csv_content = """package_id,surgery_id,package_type,status,submitted_time,estimated_processing_time,current_location,priority,notes
"""

        csv_path = self.create_temp_csv(csv_content)
        packages = self.loader.load_packages(csv_path)

        assert len(packages) == 0

        # Clean up
        os.unlink(csv_path)

    def test_load_surgeries_nonexistent_file(self):
        """Test loading nonexistent file"""
        with pytest.raises(DataLoadError):
            self.loader.load_surgeries("/nonexistent/path/to/file.csv")

    def test_warnings_accumulation(self):
        """Test that warnings are accumulated"""
        self.loader.clear_warnings()

        self.loader.add_warning("Warning 1")
        self.loader.add_warning("Warning 2")

        warnings = self.loader.get_warnings()
        assert len(warnings) == 2
        assert "Warning 1" in warnings
        assert "Warning 2" in warnings


class TestConvenienceFunctions:
    """Test convenience functions"""

    def test_load_surgeries_from_csv(self):
        """Test convenience function for loading surgeries"""
        csv_content = """surgery_id,surgery_room,surgery_name,scheduled_time,estimated_duration,priority,surgeon,notes
S001,OR-1,阑尾切除术,2024-01-15 08:00:00,120,routine,张医生,
"""

        fd, path = tempfile.mkstemp(suffix='.csv', text=True)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(csv_content)

        surgeries = load_surgeries_from_csv(path)
        assert len(surgeries) == 1
        assert surgeries[0].surgery_id == "S001"

        os.unlink(path)

    def test_load_packages_from_csv(self):
        """Test convenience function for loading packages"""
        csv_content = """package_id,surgery_id,package_type,status,submitted_time,estimated_processing_time,current_location,priority,notes
P001,S001,普外器械包,pending,2024-01-14 14:00:00,240,CSSD,routine,
"""

        fd, path = tempfile.mkstemp(suffix='.csv', text=True)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(csv_content)

        packages = load_packages_from_csv(path)
        assert len(packages) == 1
        assert packages[0].package_id == "P001"

        os.unlink(path)


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])

import pytest  # noqa: E402