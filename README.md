# 闲鱼自动回复 · 懒猫微服

包名为 `peter.lazycat.app.zhinianboke`，默认子域名为 `zhinianboke`。本适配器打包 GitHub 上的主系统，包含网页管理后台、消息服务、定时任务、MySQL 和 Redis。上游版本由完整的 Git 提交 SHA 标识。[上游源码](https://github.com/zhinianboke/xianyu-auto-reply)

## 安装和首次使用

安装对应版本的 LPK，打开应用并登录微服。微服管理员在应用管理的 **backend-web** 容器终端运行以下命令，读取该实例生成的初始管理员密码。应用管理员名为 `admin`。

```sh
cat /lzcapp/var/private/admin-password
```

首次登录后请在个人设置中修改密码。该文件仅记录初始密码。以后端其他用户的身份登录时，使用各自的应用账号。首次登录时可取消「记住」选项。选择记住并登录成功后，再次打开应用会自动进入仪表盘。手动退出后可切换账号；已保存的密码失效时，登录页会提示重新输入。后台登录滑块默认关闭，管理员可在基础设置中重新启用。网盘文件选择器支持导入、导出，也可选择本地文件。

本应用使用独立的数据目录。MySQL、Redis、上传附件、备份等持久化在应用的 `/lzcapp/var` 中。启用闲鱼业务前，请配置自己的闲鱼账号及需要的 AI 服务。遇到闲鱼安全验证时，在官方客户端手动完成验证并更新登录状态。普通扫码、手动提供授权登录态及后台管理与第三方验证分别处理。

## 在 GitHub 手动更新

进入 **Actions → 手动构建闲鱼自动回复 → Run workflow**。留空会重建 `upstream.lock.json` 指定的版本。选择其他版本时，输入上游完整的 40 位 Git 提交 SHA 和新的三段式懒猫版本号，例如 `1.0.1`。工作流只接受手动触发。

工作流会获取这份源码，检查适配补丁适用范围，构建并测试，调用 `lzc-cli` 打包，再把版本化的 LPK 上传为 Actions artifact。勾选 **同时发布 GitHub Release** 时，还会在本适配器仓库创建版本标签并附上 LPK。由维护者下载、真机验证，再决定是否提交商店审核。已发布的版本请使用新版本号。更新仓库默认构建版本时，同时更新 `upstream.lock.json` 与 `package.yml`。

## 本机构建

需要 Linux amd64、Docker、Python 3.12、Git、Node.js/npm、PyYAML 和 `@lazycatcloud/lzc-cli@2.0.9`。在适配器根目录执行：

```sh
npm install --global @lazycatcloud/lzc-cli@2.0.9
git clone https://github.com/zhinianboke/xianyu-auto-reply.git ../zhinianboke-upstream
git -C ../zhinianboke-upstream checkout --detach "$(python3 -c 'import json; print(json.load(open("upstream.lock.json"))["revision"])')"
node --test tests/inject*
python3 scripts/package.py ../zhinianboke-upstream
```

构建输出在 `dist/`。本地也可向 `scripts/package.py` 传入 `--revision` 和 `--version`。LPK 内的 `content/source.json` 记录实际使用的上游 SHA 和应用版本。涉及安全验证、数据库初始化或依赖的上游改动需要复核补丁和锁文件。

## 镜像、路由和数据

`image-sources.json` 固定 amd64 源镜像摘要，`images.lock.json` 记录懒猫转存结果。构建使用已有锁。基础镜像更新时，维护者修改源摘要，运行 `python3 scripts/copy-images.py`，同步 `lzc-manifest.yml` 中对应服务的镜像地址，再提交新锁及清单；脚本读取 `LZC_API_TOKEN` 或在私有终端提示输入。三个 Python 服务共用同一运行时镜像。Python 依赖固定在 `patches/python-amd64.lock`，安装到镜像内的 `/opt/zhinianboke/python`。更新依赖或浏览器基础镜像时，先用 `scripts/build-runtime.sh "$TAG"` 构建 linux/amd64 镜像，推送到懒猫可读取的仓库，再用推送返回的摘要更新 `image-sources.json` 的 `python` 项并执行上述转存步骤。日常打包直接复用锁定的官方镜像。构建会拒绝携带旧的 Python 依赖目录或超过 200 MB 的 LPK。

公开路径仅为纯文本存活检查 `/frontend-health`；管理页面、业务 API 和网盘文件桥需要微服身份。应用内的角色权限继续由上游管理。部署在共享微服时，仅向需要使用此后台的用户分配应用权限。

懒猫接入依据：[公开路径](https://developer.lazycat.cloud/getting-started/http-route-backend.html#step-configure-public-path) · [文件选择器](https://developer.lazycat.cloud/lazycat-file-picker-auto-intercept.html) · [账号凭据注入](https://developer.lazycat.cloud/advanced-injects.html)。上游许可及使用说明随固定源码发布。[上游说明](https://github.com/zhinianboke/xianyu-auto-reply#readme)

部署后可在未登录的会话请求 `https://zhinianboke.<微服域名>/frontend-health`，响应应为 `ok`。同一会话访问首页及业务 API 应转去微服登录。首次安装时数据库建表可能需要数分钟。测试环境使用合成数据即可验证账号、规则和网盘读写，真实发货需要另外配置闲鱼卖家账号。
