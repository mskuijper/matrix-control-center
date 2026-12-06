from app.widgets.base import BaseWidget
from app.widgets.clock_widget import ClockWidget
from app.widgets.text_widget import StaticTextWidget, DateWidget
from app.widgets.scroll_widget import ScrollTextWidget
from app.widgets.sensor_widget import CpuTempWidget, FanStatusWidget, FreeMemWidget
from app.widgets.image_widget import ImageWidget
from app.widgets.weather_widget import WeatherWidget

WIDGET_REGISTRY: dict[str, type[BaseWidget]] = {
    "clock":         ClockWidget,
    "date":          DateWidget,
    "static_text":   StaticTextWidget,
    "scroll_text":   ScrollTextWidget,
    "cpu_temp":      CpuTempWidget,
    "fan_status":    FanStatusWidget,
    "free_mem":      FreeMemWidget,
    "image":         ImageWidget,
    "weather":       WeatherWidget,
}


def widget_from_dict(data: dict) -> BaseWidget:
    widget_type = data.get("type", "static_text")
    cls = WIDGET_REGISTRY.get(widget_type, StaticTextWidget)
    return cls(data)
