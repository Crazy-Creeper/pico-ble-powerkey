import bluetooth
import time
from machine import Pin
from ble_advertising import advertising_payload  # 与 ble_advertising.py 放同一目录
from micropython import const

# ==== GPIO 定义 ====

# 用于指示“收到数据”的 LED：Pin(19)
RX_led_pin = Pin(19, Pin.OUT)
RX_led_pin.off()

# 用于指示“是否已连接”的板载 LED（Pico W 上通常是 "LED"）
led_onboard = Pin("LED", Pin.OUT)
led_onboard.off()

# 用于驱动继电器的 GPIO，引脚 10、11 做示例
# Pin(10) 实际输出信号，控制继电器吸合
# Pin(11) 如果不需要，可以不使用
power_pin1 = Pin(10, Pin.OUT)
power_pin2 = Pin(11, Pin.OUT)

# 上电默认 off，不触发继电器
power_pin1.off()
power_pin2.off()

# ==== BLE 常量定义 ====
_IRQ_CENTRAL_CONNECT = const(1)
_IRQ_CENTRAL_DISCONNECT = const(2)
_IRQ_GATTS_WRITE = const(3)

_FLAG_READ = const(0x0002)
_FLAG_WRITE_NO_RESPONSE = const(0x0004)
_FLAG_WRITE = const(0x0008)
_FLAG_NOTIFY = const(0x0010)

# 定义 UART Service / TX Char / RX Char
_UART_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
_UART_TX = (
    bluetooth.UUID("6E400003-B5A3-F393-E0A9-E50E24DCCA9E"),
    _FLAG_READ | _FLAG_NOTIFY,
)
_UART_RX = (
    bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E"),
    # 同时支持有响应写 (_FLAG_WRITE) + 无响应写 (_FLAG_WRITE_NO_RESPONSE)
    _FLAG_WRITE | _FLAG_WRITE_NO_RESPONSE,
)
_UART_SERVICE = (
    _UART_UUID,
    (_UART_TX, _UART_RX),
)


class BLESimplePeripheral:
    """
    简化的 BLE 外设类，带 NUS (UART-like) Service:
      - TX Char: 通知 / 可读
      - RX Char: 写 / 无响应写
    """

    def __init__(self, ble, name="CBle"):
        self._ble = ble
        self._ble.active(True)
        self._ble.irq(self._irq)

        # 注册 NUS 服务
        ((self._handle_tx, self._handle_rx),) = self._ble.gatts_register_services((_UART_SERVICE,))
        self._connections = set()
        self._write_callback = None

        # 构建广播数据
        self._payload = advertising_payload(name=name, services=[_UART_UUID])
        # 开始广播
        self._advertise()

    def _irq(self, event, data):
        if event == _IRQ_CENTRAL_CONNECT:
            conn_handle, _, _ = data
            print("New connection", conn_handle)
            self._connections.add(conn_handle)

        elif event == _IRQ_CENTRAL_DISCONNECT:
            conn_handle, _, _ = data
            print("Disconnected", conn_handle)
            self._connections.remove(conn_handle)
            # 继续广播
            self._advertise()

        elif event == _IRQ_GATTS_WRITE:
            conn_handle, value_handle = data
            value = self._ble.gatts_read(value_handle)
            # 若是 RX Char 被写入且有回调，调用回调
            if value_handle == self._handle_rx and self._write_callback:
                self._write_callback(value)

    def send(self, data):
        """发送 data 给所有已连接的 Central，使用 TX Char notify"""
        for conn_handle in self._connections:
            self._ble.gatts_notify(conn_handle, self._handle_tx, data)

    def is_connected(self):
        """是否至少有一个 Central 连接上来"""
        return len(self._connections) > 0

    def _advertise(self, interval_us=500000):
        print("Starting advertising")
        self._ble.gap_advertise(interval_us, adv_data=self._payload)

    def on_write(self, callback):
        """
        当 Central 写数据到 RX Char 时调用 callback(data: bytes)
        """
        self._write_callback = callback


def main():
    # 初始化 BLE 外设
    ble = bluetooth.BLE()
    p = BLESimplePeripheral(ble, name="CBle")

    info_buffer = b""

    # 定义当 RX Char 被写入时的回调
    def on_rx(data):
        nonlocal info_buffer
        print("RX:", data)
        info_buffer = data

        # 点亮 RX_led_pin 约 10ms 提示收到数据
        RX_led_pin.on()
        time.sleep_ms(10)
        RX_led_pin.off()

        # 处理命令
        if data == b"ON":
            # 继电器吸合 0.5 秒 => 开机
            power_pin1.on()
            time.sleep_ms(500)
            power_pin1.off()

        elif data == b"SHUTDOWN":
            # 继电器吸合 5 秒 => 模拟长按关机
            power_pin1.on()
            time.sleep(5)  # time.sleep(5) = 5秒
            power_pin1.off()

    # 注册写入回调
    p.on_write(on_rx)

    while True:
        if p.is_connected():
            led_onboard.on()
            # 每秒发送一次回显消息
            to_send = b"Echo: " + info_buffer + b" / " + str(time.ticks_ms()).encode()
            print("TX:", to_send)
            p.send(to_send)

        else:
            led_onboard.off()

        time.sleep_ms(1000)


# 改名为 main() 并在脚本底部直接调用
if __name__ == "__main__":
    main()

