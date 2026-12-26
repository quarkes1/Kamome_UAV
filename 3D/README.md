# KAMOME 打印件

[装配与供电](../docs/HARDWARE.md) · [项目首页](../README.md)

从机体顶部向下依次安装雷达转接板、电子设备托板和下视相机支架。三组模型各有可修改的 FreeCAD 源文件和用于切片的 STL。仿中板布局的自制顶板没有单独的模型文件。

| 部件 | 可编辑源文件 | 打印网格 | 位置 |
|---|---|---|---|
| 雷达转接板 | [FreeCAD](01_Mid360_Adapter.FCStd) | [STL](01_Mid360_Adapter.stl) | 顶层支架上方，承载 MID-360 |
| 电子设备托板 | [FreeCAD](02_M100_Electronics_Tray.FCStd) | [STL](02_M100_Electronics_Tray.stl) | 固定 Jetson，下挂飞控和测距模块 |
| 相机 L 型转接件 R2 | [FreeCAD](07_M100_Camera_L_Bracket_R2.FCStd) | [STL](07_M100_Camera_L_Bracket_R2.stl) | 连接中板云台相机固定板与下视 K230 |

打印前先按实物核对孔距、板厚、铜柱高度和接头空间。修改 FreeCAD 源文件后重新导出同名 STL，并在切片软件里复核尺寸。装配完成后检查线束是否受拉、Jetson 散热通道是否通畅，再从雷达和下视传感器的视角检查遮挡。
