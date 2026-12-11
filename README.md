# 动态简历网站（Flask + MySQL + Redis + Nginx + Kubernetes）

一个可公网访问、内容可在线编辑的个人简历站：访客浏览六个板块，管理员登录后台直接改文字、增删项目、上传配图，保存即生效——替代改一行就要重新导出 PDF 的传统简历。

**在线预览：<http://49.233.129.212>**

![首页](docs/screenshot-home.png)

线上运行状态（Nginx 监听 80、Flask 监听 5000，自 2026.11 起持续运行）：

![线上运行状态](docs/screenshot-server.png)

> 项目目标不是"做个网页"，而是完整走一遍「应用开发 → 容器化 → 编排部署 → 公网发布 → 运维排障 → 文档交付」的工程闭环。

---

## 功能

| 模块 | 说明 |
|---|---|
| 首页展示 | 个人优势 / 专业技能 / 实习经历 / 项目经历 / 教育经历 / 联系方式，滚动分屏 |
| 项目列表 | 独立列表页，支持分页、关键字搜索、点击查看详情 |
| 管理员登录 | 用户名 + 密码，bcrypt 校验，登录发放 Token |
| 后台编辑 | 在线修改各板块文字与配图，保存后前台即时生效 |
| 项目 CRUD | 新增 / 编辑 / 删除项目条目 |
| 图片上传 | 上传配图并归档到持久化目录，web 与 nginx 共享 |

## 架构

```mermaid
flowchart LR
    U[浏览器] --> N[Nginx :80]
    N -->|静态资源| S[frontend/ HTML·CSS·JS]
    N -->|/api/* 反向代理| F[Flask app.py :5000]
    F --> M[(MySQL 8)]
    F --> C[(Redis 7<br/>Token 会话 / 失败计数)]
    F --> P[frontend/uploads<br/>PVC 持久化]
```

## 技术栈

| 层次 | 选型 | 用途 |
|---|---|---|
| 后端 | Python 3.11 / Flask 3 | REST 接口，单文件可读 |
| 数据库 | MySQL 8.0 | 简历数据、项目条目，参数化查询防注入 |
| 缓存 | Redis 7 | Token 会话（2h TTL）、登录失败计数限流 |
| Web 服务器 | Nginx | 静态资源直出 + `/api` 反向代理 |
| 容器 | Docker / docker-compose | 本地一键起三件套 |
| 编排 | Kubernetes（minikube） | Deployment 3 副本、探针、PVC、Ingress |
| 前端 | 原生 HTML/CSS/JS | 无构建步骤，便于直接托管 |

## 快速开始

```bash
# 1. 启动 MySQL + Redis + Flask + Nginx
docker compose up -d

# 2. 访问
#    前台      http://localhost:8080
#    后台登录  http://localhost:8080/login.html
#    接口   curl http://localhost:8080/api/profile
```

首次启动会自动执行 `init.sql` 建库建表并写入演示数据。**部署前请修改 `init.sql` 中的联系方式与 `k8s/02-secret.yaml` 中的数据库密码。**

## Kubernetes 部署

```bash
minikube start --cpus=2 --memory=3500
minikube addons enable ingress

K="minikube kubectl --"
$K apply -f k8s/01-namespace.yaml
$K create configmap mysql-init --from-file=init.sql -n resume-demo
$K apply -f k8s/03-configmap.yaml
$K apply -f k8s/02-secret.yaml
$K apply -f k8s/04-mysql.yaml
$K apply -f k8s/05-redis.yaml
$K apply -f k8s/09-uploads.yaml
$K apply -f k8s/06-web.yaml
$K apply -f k8s/07-nginx.yaml
$K apply -f k8s/08-ingress.yaml

$K get pods,pvc,ingress -n resume-demo
```

> 注意：Secret / ConfigMap 必须先于引用它们的 Deployment 创建；`mysql-init` 必须先于 MySQL。

## 目录结构

```
resume-site/
├── app.py                  # Flask 后端：8 个 REST 接口
├── init.sql                # 建库建表 + 演示数据
├── requirements.txt
├── Dockerfile              # 应用镜像
├── Dockerfile.nginx        # 前端静态镜像
├── docker-compose.yml      # 本地一键启动
├── frontend/               # 前端页面
│   ├── index.html          # 首页
│   ├── projects.html       # 项目列表
│   ├── login.html          # 后台登录
│   ├── edit.html           # 后台编辑
│   └── uploads/            # 上传配图（不入库）
├── nginx/default.conf      # 反向代理与静态托管
├── k8s/                    # 9 份 Kubernetes 清单
└── docs/                   # 6 份交付文档
```

## 设计要点

**安全**

- 密码 bcrypt 加盐哈希（cost 12），不可逆、不落明文
- 写接口校验 `Authorization` Token，未登录返回 403
- 同一账号连续 5 次失败锁定 5 分钟（Redis `incr` + `expire` + `ttl`）
- 全部 SQL 参数化（`%s` 占位符），避免注入
- 数据库密码经 K8s Secret 注入，不进镜像、不进仓库

**可靠性**

- MySQL / Redis / uploads 三处挂载 PVC，Pod 重启数据不丢
- web 3 副本 + Service 负载均衡
- `readinessProbe` 决定是否接流量，`livenessProbe` 决定是否重启
- 普通配置放 ConfigMap，改配置不需要重打镜像

**部署与运维**

- 扩缩容：`kubectl scale deployment/web --replicas=5`
- 发布与回滚：`kubectl set image` → `kubectl rollout undo`
- 备份恢复：`mysqldump` 导出 → 管道回灌
- 排障顺序：**Pod → Service → Endpoints → Ingress**，逐层收敛

## 踩坑记录

真实遇到并解决的问题，完整版见 [`docs/03-部署实施手册.md`](docs/03-部署实施手册.md)。

| 现象 | 根因 | 解决 |
|---|---|---|
| `docker build` 报 DNS 解析失败 | 构建容器 DNS 指向 `127.0.0.53` | 构建加 `--network=host` |
| YAML 报 `mapping values are not allowed` | 终端粘贴吞换行 | 改用文件传输，不粘贴多行 |
| 初始化后中文乱码 | 客户端默认 latin1 读 UTF-8 脚本 | `init.sql` 首行加 `SET NAMES utf8mb4` |
| PyMySQL 报缺 `cryptography` | MySQL 8 默认 `caching_sha2_password` | 依赖里加 `cryptography` |
| Pod `ImagePullBackOff` | 集群内拉不到镜像 / 指纹不存在 | 宿主机 `docker pull` → `minikube image load` |
| Ingress 控制器一直 `ContainerCreating` | certgen Job 拉不到镜像 | 手工生成证书写入 Secret |
| 上传图片前台不显示 | 文件写在 web Pod 内，nginx 看不到 | 新增 `uploads-pvc` 供两者共享挂载 |

## 文档

| 文档 | 内容 |
|---|---|
| [产品定义](docs/01-产品定义.md) | 产品边界、目标用户、成功标准 |
| [需求分析](docs/02-需求分析.md) | 功能 / 非功能需求、技术取舍 |
| [部署实施手册](docs/03-部署实施手册.md) | 环境清单、部署顺序、排错记录 |
| [测试验收](docs/04-测试验收.md) | 测试用例与验收结论 |
| [运维手册](docs/05-运维手册.md) | 启停、扩缩容、回滚、备份、故障处理表 |
| [AI 使用说明](docs/06-AI使用说明.md) | AI 参与范围与验证方式 |

## License

MIT
