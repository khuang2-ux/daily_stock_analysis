# 创作者观点周报设置说明

该流程每周一 08:40（中国标准时间）运行，读取指定频道近 7 天新发的公开视频，使用可取得的公开字幕生成摘要。当前先用4个已核对频道试行，不是全平台排名。会员限定视频不会处理；无字幕时只保留来源链接。

## 准备两个 API key
1. YouTube key：在 Google Cloud Console 创建项目，启用 YouTube Data API v3，并创建 API key。建议限制该 key 仅用于 YouTube Data API v3。
2. Gemini key：在 Google AI Studio 创建 API key。

## 添加到 GitHub（只需一次）
1. 打开仓库 khuang2-ux/daily_stock_analysis。
2. 进入 Settings → Secrets and variables → Actions。
3. 点 New repository secret，添加：
   - Name: YOUTUBE_API_KEY；Secret: 粘贴 YouTube key。
   - Name: GEMINI_API_KEY；Secret: 粘贴 Gemini key。
4. 进入 Actions → Creator opinion digest → Run workflow → Run workflow。
5. 完成后等待 Pages 部署，再刷新看板。此后每周一自动运行。

密钥不会放进网页或仓库文件。摘要和视频链接会显示在公开 Pages 网站上。API 用量/费用依各自账户条款。
