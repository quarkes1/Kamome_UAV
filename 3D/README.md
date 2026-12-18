# KAMOME 打印件

[装配与供电](../docs/HARDWARE.md) · [项目首页](../README.md)

| 部件 | 可编辑源文件 | 打印网格 | 位置 |
|---|---|---|---|
| 雷达转接板 | [FreeCAD](01_Mid360_Adapter.FCStd) | [STL](01_Mid360_Adapter.stl) | 顶层支架上方，承载 MID-360 |
| 电子设备托板 | [FreeCAD](02_M100_Electronics_Tray.FCStd) | [STL](02_M100_Electronics_Tray.stl) | 固定 Jetson，下挂飞控和测距模块 |
| 相机 L 型转接件 R2 | [FreeCAD](07_M100_Camera_L_Bracket_R2.FCStd) | [STL](07_M100_Camera_L_Bracket_R2.stl) | 连接中板云台相机固定板与下视 K230 |

先按实物复核孔距、板厚、铜柱高度和接口避让。切片前核对导入尺寸，修改 FreeCAD 源文件后同步导出同名 STL。装配时检查 Jetson 散热、线束应力、雷达视场以及下视传感器遮挡。当前目录只有表中三组文件，未单列仿中板的顶板模型。
