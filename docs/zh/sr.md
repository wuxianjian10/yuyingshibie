# 语音识别

在Windows 10和Windows 11上，可以使用Windows语音识别。

## 直接调用模式

该模式可以直接调用Windows语音识别模型，性能更好，且可以用于Windows 10。

::: danger
**由于微软更改了较新版本语言包的加密方法，系统中安装的语言包和下载的较新版本语言包无法直接使用，欲使用请参阅[此文章](https://www.bilibili.com/read/cv42198812/)。**
:::

在Windows 11上，可以直接检测到系统内已安装的语言及其语音识别模型，在`核心设置`->`其他`->`语音识别`中，选择要识别的语言，并将该功能激活，即可开始使用。如果需要识别的语言没有出现在选项中，请在系统内安装对应语言，或寻找对应语言的识别模型将其解压到软件目录中。

在 Windows 10 上，系统内缺少必要的运行时和识别模型；或者 Windows 11 的版本过低，系统内置运行时版本过旧。可以先打开[兼容的运行时和中日英语言识别模型](https://lunatranslator.org/Resource/DirectLiveCaptions.zip)页面，手动下载并解压到软件目录中，软件会尝试识别其中的运行时和模型。此链接只提供手动下载入口，不会自动安装。

较新的 Windows 语言包和运行时可能使用了不同的加密方式，与当前 MSSR 不兼容。下载后如果模型没有出现或运行时报版本/解密错误，请改用上方兼容包或查看版本说明，不要把“能下载”当作“能使用”。

如果需要其他语言的识别模型，可以在 https://store.rg-adguard.net/ 中选择 `PackageFamilyName`，粘贴完整名称后手动下载并解压到软件目录。常用语言如下：

- 英语：`MicrosoftWindows.Speech.en-US.1_cw5n1h2txyewy`
- 韩语：`MicrosoftWindows.Speech.ko-KR.1_cw5n1h2txyewy`
- 日语：`MicrosoftWindows.Speech.ja-JP.1_cw5n1h2txyewy`

下载页面只会在浏览器中打开；请在页面中选择合适的 MSIX 文件并自行解压。

::: details store.rg-adguard.net
![img](https://image.lunatranslator.org/zh/srpackage.png)
:::

## 间接读取模式

该模式通过读取**LiveCaptions**窗口文字来间接实现，仅能用于Windows 11。性能稍差，但不会有License和运行时兼容性问题。

在Windows 11上，激活并切换到该模式后即可使用。
