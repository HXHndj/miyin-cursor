弥音 Crimson Air · 17 款静态指针
source 保存 ImageGen 生成原图及提示词。export/png 是 64 像素透明素材，psd 与 Pixel Studio 工程按描边、红色、珍珠金色分层。cur 为纯指针，character-cur 配原有弥音，fixed 按尺寸单独导出。
在原仓库 Pixel Studio 中打开 CrimsonAir- 开头的工程。python -B miyin/v2/crimson-air/build.py 从已存工程重新导出。--init 仅创建缺失工程，--draft 从生图底稿重新取样到 draft。依赖原仓库的 Pixel Studio、v2 素材及脚本。
