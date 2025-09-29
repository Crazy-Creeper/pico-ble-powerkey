# pico-ble-powerkey
基于 Raspberry Pi Pico 的 BLE 开机按键项目
是否因为机箱的位置开机困难而困扰呢，这是一个 基于Raspberry Pi Pico W 无线的蓝牙开机按钮 实现方案

## 功能

- 桌面端 Central：检测按键并发送 ON/SHUTDOWN 命令
- 机箱端 Peripheral：接收命令控制继电器，支持 ON 短按和 SHUTDOWN 长按
- BLE NUS 服务通信
- LED 指示连接状态和数据接收

## 使用

1. 将桌面端代码上传到 Pico W
2. 将机箱端代码上传到另一个 Pico W
3. 启动机箱端设备，打开 BLE 广播
4. 桌面端设备扫描并连接，按键操作即可控制机箱开关

## 文件说明

- `desktop_central.py`：桌面端主程序
- `case_peripheral.py`：机箱端主程序
- `ble_advertising.py`：BLE 广播辅助模块
