import bluetooth
import time
from machine import Pin
from micropython import const
import rp2  # 新增
from ble_advertising import decode_name


_IRQ_SCAN_RESULT           = const(5)
_IRQ_SCAN_DONE             = const(6)
_IRQ_PERIPHERAL_CONNECT    = const(7)
_IRQ_PERIPHERAL_DISCONNECT = const(8)
_IRQ_GATTC_SERVICE_RESULT  = const(9)
_IRQ_GATTC_SERVICE_DONE    = const(10)
_IRQ_GATTC_CHARACTERISTIC_RESULT = const(11)
_IRQ_GATTC_CHARACTERISTIC_DONE   = const(12)
_IRQ_GATTC_WRITE_DONE      = const(17)
_IRQ_GATTC_NOTIFY          = const(18)

NUS_SERVICE_UUID = bluetooth.UUID("6E400001-B5A3-F393-E0A9-E50E24DCCA9E")
NUS_RX_CHAR_UUID = bluetooth.UUID("6E400002-B5A3-F393-E0A9-E50E24DCCA9E")

class BLECentralNUS:
    def __init__(self):
        self._ble = bluetooth.BLE()
        self._ble.active(True)
        self._ble.irq(self._irq)

        self._addr_type = None
        self._addr = None
        self._conn_handle = None

        self._nus_service_handle = None
        self._nus_rx_char_handle = None

        # 启动扫描
        self._ble.gap_scan(30000, 30000, 30000, True)
        print("正在扫描 BLE 设备...")

    def _irq(self, event, data):
        if event == _IRQ_SCAN_RESULT:
            addr_type, addr, adv_type, rssi, adv_data = data
            name = decode_name(adv_data) or "?"
            if name == "CBle":
                print("发现目标设备 CBle，RSSI 值:", rssi)
                self._ble.gap_scan(None)
                self._addr_type = addr_type
                self._addr = bytes(addr)
                print("开始连接到设备:", self._addr)
                self._ble.gap_connect(addr_type, self._addr)

        elif event == _IRQ_SCAN_DONE:
            print("扫描结束")

        elif event == _IRQ_PERIPHERAL_CONNECT:
            conn_handle, addr_type, addr = data
            self._conn_handle = conn_handle
            print("连接成功，目标地址:", addr)
            self._ble.gattc_discover_services(conn_handle)

        elif event == _IRQ_PERIPHERAL_DISCONNECT:
            conn_handle, _, _ = data
            if conn_handle == self._conn_handle:
                print("连接断开，连接句柄:", conn_handle)
                self._conn_handle = None
                print("重新开始扫描...")
                self._ble.gap_scan(30000, 30000, 30000, True)

        elif event == _IRQ_GATTC_SERVICE_RESULT:
            conn_handle, start_handle, end_handle, uuid = data
            if conn_handle == self._conn_handle and uuid == NUS_SERVICE_UUID:
                self._nus_service_handle = (start_handle, end_handle)
                print("找到 NUS 服务")

        elif event == _IRQ_GATTC_SERVICE_DONE:
            if self._nus_service_handle:
                start_handle, end_handle = self._nus_service_handle
                self._ble.gattc_discover_characteristics(self._conn_handle, start_handle, end_handle)
            else:
                print("未找到 NUS 服务？")

        elif event == _IRQ_GATTC_CHARACTERISTIC_RESULT:
            conn_handle, def_handle, value_handle, properties, uuid = data
            if conn_handle == self._conn_handle and uuid == NUS_RX_CHAR_UUID:
                self._nus_rx_char_handle = value_handle
                print("找到 NUS RX 特征值，句柄:", value_handle)

        elif event == _IRQ_GATTC_CHARACTERISTIC_DONE:
            print("特征值发现完成")

        elif event == _IRQ_GATTC_WRITE_DONE:
            conn_handle, value_handle, status = data
            if conn_handle == self._conn_handle:
                print("写操作完成，句柄=%d, 状态=%d" % (value_handle, status))

        elif event == _IRQ_GATTC_NOTIFY:
            conn_handle, value_handle, notify_data = data
            if conn_handle == self._conn_handle:
                #print("收到通知，句柄:", value_handle, "数据:", notify_data)
                notify_data_bytes = bytes(notify_data)
                print("收到通知，句柄:", value_handle, "数据:", notify_data_bytes)

    def send_on(self):
        """
        无响应写: 发送 b'ON' 命令给外设。
        用 try/except 捕获 OSError(114) 避免频繁写。
        """
        if self.is_ready():
            try:
                # mode=1 => WRITE_WITHOUT_RESPONSE
                self._ble.gattc_write(self._conn_handle, self._nus_rx_char_handle, b"ON", 1)
                print("发送 ON 成功")
            except OSError as e:
                if e.args[0] == 114:
                    print("上一次写操作尚未完成，跳过本次发送")
                else:
                    raise
        else:
            print("尚未就绪：无可用连接或 RX 特征值句柄")

    def send_tunoff(self):
        """
        无响应写: 发送 b'SHUTDOWN' 命令给外设。
        """
        if self.is_ready():
            try:
                self._ble.gattc_write(self._conn_handle, self._nus_rx_char_handle, b"SHUTDOWN", 1)
                print("发送 SHUTDOWN 成功")
            except OSError as e:
                if e.args[0] == 114:
                    print("上一次写操作尚未完成，跳过本次发送")
                else:
                    raise
        else:
            print("尚未就绪：无可用连接或 RX 特征值句柄")

    def is_ready(self):
        return (self._conn_handle is not None) and (self._nus_rx_char_handle is not None)

def main():
    central = BLECentralNUS()

    btn = Pin(15, Pin.IN, Pin.PULL_UP)

    pressed_last = False
    press_start = 0
    action_done = False  # 是否已经处理过本次按下

    while True:
        # 检测 Pico 的 bootsel 按键
        if rp2.bootsel_button():
            print("Bootsel 按键被按下，发送 SHUTDOWN...")
            central.send_tunoff()
            time.sleep_ms(500)

        # 下面是普通按键逻辑
        pressed_now = (btn.value() == 0)  # 低电平表示按下

        if pressed_now and not pressed_last:
            # 按下瞬间
            press_start = time.ticks_ms()
            action_done = False

        if pressed_now and not action_done:
            if time.ticks_diff(time.ticks_ms(), press_start) > 200:
                print("按键按下超过 200ms：发送 ON 命令")
                central.send_on()
                action_done = True

        if not pressed_now and pressed_last:
            print("按键已松开")

        pressed_last = pressed_now
        time.sleep_ms(50)

if __name__ == "__main__":
    main()

