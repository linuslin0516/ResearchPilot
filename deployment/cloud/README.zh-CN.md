[English](README.md) | [简体中文](README.zh-CN.md)

<a id="gcp-judge-demo-group-a--qwen3-8b"></a>

# GCP 评审演示：Group A + Qwen3-8B

整个应用运行在GCP上。评审只需一个浏览器即可。无需本地GPU、大学网络、GitHub登录、API密钥或软件安装。所选模型是与本地RTX 3080上使用的相同Qwen3-8B Q4_K_M文件，而不是Qwen3-14B。

<a id="accepted-deployment"></a>

## 已验收部署

- 应用源码：Michael `c360f4dcedf93cb6d69c3b783eb9ee1692916f4f`（Group A包含五个示例和响应时间）。
- 项目 `cs6120-nlp-lab1`，VM `researchpilot-judges`，可用区 `us-central1-c`。
- `g2-standard-8`：一个NVIDIA L4, 8 vCPU，32 GiB RAM，100 GB平衡持久磁盘。
- Ubuntu 24.04镜像 `common-cu129-ubuntu-2404-nvidia-580-v20261125`来自 `deeplearning-platform-release`；观察到NVIDIA驱动器 580.178.04.
- 公共URL：<https://researchpilot-34-71-254-105.sslip.io/>。区域静态IP：`34.71.254.105`。
- Nginx暴露HTTPS并重定向HTTP。Streamlit和llama.cpp仅监听 `127.0.0.1`，端口 8501和 8000分别。仅允许 80/443公开；SSH限制为Google IAP。
- CPU应用在Docker中运行，使用主机网络以访问仅限环回的模型服务。模型作为同一VM上的独立无特权systemd服务运行。运行时不需要VM服务账户或GitHub凭据。
- 模型、运行时版本、SHA256、上下文和采样设置：[model.json](model.json)。证据预算 4096，输出上限 1024，上下文 8192，关闭思考，一个推理槽。Group A 只调用一次生成。12 月 7 日前端新增真实 SSE 流式输出和可查看的 RAG 过程，CLI 保持同步输出；仍使用 Qwen3-8B。请通过[更新验收记录](../docs/STREAMING_VALIDATION_2026-12-07.md)区分本地验收与云端实际版本。

<a id="data-and-validation"></a>

## 数据和验证

使用**原始**data-v2摘要语料库，加上单独构建的 `section-384-hdremb`全文索引，不使用旧的 192 索引或 titlefix 版本。所需资源在 [../configs/assets.json](../configs/assets.json)。所有七个原始SHA256值在云应用容器内通过。有 10,679个摘要向量和 419,133个正文向量覆盖 10,679篇论文；两个索引都有 768个维度。所需索引和元数据文件总大小为 901,460,108字节。

挂载布局：

```text
/opt/researchpilot/
  deployment/                 # this standalone deployment tree
  data/vectordb/papers_abstracts/{config.json,meta.parquet,index.faiss}
  data/vectordb/papers_fulltext_384/{config.json,meta.parquet,index.faiss}
  data/processed/papers_meta.parquet
  models/Qwen3-8B-Q4_K_M.gguf
  llama/                      # official Linux CUDA 12.8 release binaries
  reports/acceptance.json      # real requests and citation checks; not mock responses
```

现有的原始资产是通过IAP转移的；此仓库中不包含其大型二进制文件。在未检查哈希的情况下，不要用同名的存档文件替换它们。Hugging Face的embedding/reranker下载内容持久化存储在Docker `cloud_model-cache`卷中。Cloud权重SHA256与本地测量的Qwen文件完全匹配。

<a id="reproduce-on-a-prepared-gpu-vm"></a>

## 在准备好的GPU VM上复现

仅将`deployment/`和已验证的数据文件复制到上述布局中。保留凭证、`.git`、`.env`、SSH密钥、无关实验和模型权重不纳入Git。基础VM必须已经安装了可用的NVIDIA驱动程序（`nvidia-smi`）。在VM上运行：

```bash
sudo bash /opt/researchpilot/deployment/cloud/bootstrap-host.sh
cd /opt/researchpilot/deployment/cloud
sudo docker compose build
sudo docker compose run --rm --pull never researchpilot python scripts/check_assets.py --hashes
sudo docker compose run --rm --pull never researchpilot python scripts/check_ui.py
sudo bash activate-host.sh
# Wait until the model has finished loading:
sudo docker compose exec -T researchpilot python scripts/check_service.py
```

只有在本地预检成功之后，才允许将TCP 80/443暴露给此VM的公共前端网络标签。绝不要公开 8000 或 8501 端口。DNS 名称解析到预留 IP 后，配置 HTTPS：

```bash
sudo certbot --nginx -d YOUR_DNS_NAME --non-interactive --agree-tos --register-unsafely-without-email --redirect
```

这会创建一个普通的Let's Encrypt账户/证书；操作员必须接受其条款。演示使用的是由静态IP支持的免费sslip.io地址。对于长期托管，使用自有域名。证书和私钥保留在VM上，不在Git中。

在模型准备就绪后，运行可选的真实验收检查：

```bash
sudo install -d -o 10001 -g 10001 /opt/researchpilot/reports
sudo docker compose run --rm --pull never \
  -v /opt/researchpilot/deployment/cloud:/acceptance:ro \
  -v /opt/researchpilot/reports:/reports \
  researchpilot python /acceptance/acceptance.py
```

该脚本记录实际提交给Qwen的消息，并检查每个引用的文本是否与索引的块和发送的提示完全匹配。这是一个完整性检查，而不是语义支持的保证。需单独对照这些文本审查答案。

<a id="start-and-stop-for-the-presentation"></a>

## 演示的启动和停止

演示：**2026年12月7日, 15:00–18:00 美国/洛杉矶（PST）**。用户选择了手动启动/停止，并明确拒绝了新的IAM权限。**没有创建实例计划或新的IAM角色。**

在**14:30 PST**左右启动，然后打开公共页面并提交一个示例问题以预热应用缓存。首次请求会加载CPU检索模型，耗时更长。停止的GPU VM会释放其GPU容量，因此如果区域无库存，启动可能会失败。成功的重置测试并不能保证未来的GPU容量。演示前请检查并预留恢复时间。

通过已认证的Cloud SDK，或使用Compute Engine中的启动/停止按钮：

```bash
gcloud compute instances start researchpilot-judges --project=cs6120-nlp-lab1 --zone=us-central1-c
gcloud compute instances stop researchpilot-judges --project=cs6120-nlp-lab1 --zone=us-central1-c
```

该虚拟机有一个**最大运行时长为四小时**，其终止操作为停止。从14:30开始，安排的演示内容将在该限制范围内进行。在18:00 之后手动停止。如果提前开始，首先在虚拟机停止时调整限制，以避免干扰演示。虚拟机停止时，URL不可用；数据和保留的IP地址会保留。

Docker、Nginx以及Qwen的systemd服务在启动时会自动启动。刚启动的Qwen端点在加载时会返回503；不要仅凭网页健康端点判断模型是否准备就绪。在评委到达前，请使用`check_service.py`和一个真实的示例问题进行测试。

<a id="costs-and-troubleshooting"></a>

## 费用和故障排除

官方的US-central G2按需列表价格在12月5检查时为**每小时$0.853624312**，包括该完整虚拟机的L4, vCPU和RAM。磁盘、静态IPv4和出站网络流量是额外费用。三小时演示大约需要$2.56的虚拟机时间；包含预热的3.5小时大约需要$2.99。计费页面在部署前显示剩余$48.11；计费更新可能会有延迟。原始停用的`researchpilot-l4`虚拟机在欧洲仍有一个独立的100 GB磁盘，也会产生存储费用。赠送额度不是硬性支出上限。

官方参考：[G2定价](https://cloud.google.com/products/compute/pricing/accelerator-optimized)，[虚拟机运行时长限制](https://docs.cloud.google.com/compute/docs/instances/limit-vm-runtime)。

```bash
# On the VM:
systemctl status researchpilot-llm nginx docker
journalctl -u researchpilot-llm -n 100 --no-pager
cd /opt/researchpilot/deployment/cloud
sudo docker compose ps
sudo docker compose logs --tail 100
sudo docker stats --no-stream
nvidia-smi
free -h
df -h /
```

推理端点必须保持私有。如果外部访问失败，请按顺序检查虚拟机状态、DNS、80/443防火墙规则、Nginx和Streamlit。如果回答失败，请检查私有Qwen健康/模型端点、资产预检和容器日志。不要通过暴露模型API来修复连接问题。
