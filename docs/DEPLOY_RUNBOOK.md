# 德亨五金 AI Native ERP 生产上云与运维手册（0 专职 IT 极简版）

> **推荐云主机配置**：阿里云 / 腾讯云 华南区（深圳/广州） 4 核 8G 内存 + 100G SSD 云盘（Ubuntu 22.04 LTS），预估成本约 200–350 元/月。

---

## 一、一键上线步骤（约 15 分钟）

### 1. 安装 Docker 与拉取代码
```bash
curl -fsSL https://get.docker.com | sh
git clone https://github.com/hnrm110901-cell/dehengAINative-.git /opt/deheng-ai-erp
cd /opt/deheng-ai-erp
```

### 2. 配置生产环境变量 `.env`
```bash
cp .env.example .env
# 编辑 .env，填写：
# - DB_ROOT_PASSWORD（强密码）
# - SITE_NAME（如 erp.deheng.com）
# - ERPNEXT_API_KEY / ERPNEXT_API_SECRET（首次启动建站后生成）
# - WECOM_CORP_ID / WECOM_AGENT_ID / WECOM_AGENT_SECRET / WECOM_CALLBACK_TOKEN / WECOM_ENCODING_AES_KEY / WECOM_BRIEFING_CHAT_ID
# - LLM_API_BASE / LLM_API_KEY（如通义千问 Qwen-VL-Max）
```

### 3. 构建并启动生产栈
```bash
docker compose -f docker-compose.prod.yml --env-file .env up -d --build
```

### 4. 首次建站并安装 `deheng_ai_erp`
```bash
docker compose -f docker-compose.prod.yml exec backend bash -c '
  bench new-site --mariadb-user-host-login-scope="%" \
    --admin-password="<请替换为强密码>" \
    --db-root-username=root --db-root-password="$MYSQL_ROOT_PASSWORD" \
    --install-app erpnext --install-app deheng_ai_erp \
    --set-default erp.deheng.com
  bench --site erp.deheng.com migrate
'
```

### 5. 导入德亨/德瑞斯双主体基础数据与双事业部人事档案
```bash
docker cp scripts/bootstrap_deheng_in_container.py $(docker compose -f docker-compose.prod.yml ps -q backend):/tmp/
docker cp scripts/seed_deheng_org_hr.py $(docker compose -f docker-compose.prod.yml ps -q backend):/tmp/
docker compose -f docker-compose.prod.yml exec backend bench --site erp.deheng.com execute /tmp/bootstrap_deheng_in_container.py
docker compose -f docker-compose.prod.yml exec backend bench --site erp.deheng.com execute /tmp/seed_deheng_org_hr.py
```

---

## 二、HTTPS 域名与企业微信回调配置

推荐使用 **Caddy**（自动申请并续期 Let's Encrypt 免费 HTTPS 证书，零运维）：
```caddyfile
erp.deheng.com {
    reverse_proxy 127.0.0.1:8080
}
ai.deheng.com {
    reverse_proxy 127.0.0.1:8001
}
```
在企业微信管理后台 → 自建应用 → **接收消息设置**：
- **URL**：`https://ai.deheng.com/wecom/callback`
- **Token** / **EncodingAESKey**：与 `.env` 中 `WECOM_CALLBACK_TOKEN` / `WECOM_ENCODING_AES_KEY` 保持一致。

---

## 三、每日自动备份、早报 Cron 与干净回滚

在云服务器执行 `crontab -e` 添加两条定时任务：
```cron
# 每天凌晨 03:00 自动备份数据库
0 3 * * * cd /opt/deheng-ai-erp && bash scripts/backup_and_rollback.sh backup erp.deheng.com $(docker compose -f docker-compose.prod.yml ps -q backend) >> /var/log/deheng_backup.log 2>&1

# 每天早上 08:30 自动向管理层企微群推送三维异常早报
30 8 * * * curl -fsS -X POST http://127.0.0.1:8001/cron/daily-briefing >> /var/log/deheng_briefing.log 2>&1
```

### 紧急回滚演练（<10 分钟恢复）
```bash
bash scripts/backup_and_rollback.sh restore ./backups/deheng_erp.deheng.com_YYYYMMDD_HHMMSS_database.sql.gz erp.deheng.com <backend_container>
```

---

## 四、1 周双轨试运行验收清单（P01 / P02 / P03）

- [ ] **P01 生产周计划替代**：1F/3F 仓管用企微拍照/语音提交外协流转，组长点“确认入账”，验证《德亨生产周计划看板》实时更新。
- [ ] **P02 不良脱电扣款**：品检主管韦连切登记电镀不良退脱电单，确认自动核算外协扣款与供应商 30 天不良率预警生效。
- [ ] **P03 月结对账**：财务（黄俏珍/章洪妹）上传任意 2 家外协厂 Excel/CSV 对账单，验证 30 秒内标红数量差异与待扣脱电款。
- [ ] **合规红线抽检**：验证“仅外观确认”色板拦截量产 SO、独占客户报价不跨客户泄露、法定主账不含私账关键字。
