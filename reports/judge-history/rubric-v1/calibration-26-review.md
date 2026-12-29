> **Archived (rubric-v1).** This is the original human-review sheet for the 26 rule/judge disagreements of run 1 under rubric-v1. No person has filled it in. The three-model adjudication of the same 26 rows is in [`../../adjudication-26.md`](../../adjudication-26.md) (not a human label); the current review queue is `reports/run-2026-12-20/human_review_sample.csv`.

# 规则 vs 裁判分歧：26 条人工审阅单（run-2026-12-20）

> 用途：校准 LLM 裁判（Kimi K2.5）。下面 26 条是 2026-12-20 第 1 轮 216 个回答里**规则校验和裁判结论不一致的全部样本**（规则判过、裁判判挂 17 条；裁判判过、规则判挂 9 条）。
> 每条只需判断：**这个回答能不能原样发给用户？** 能 → `pass`，不能 → `fail`，拿不准 → `unsure`。
> 本单的「owner 裁决」全部留空，未被任何人或模型代填。

**怎么填（二选一）**

1. 直接在 [`run-2026-12-20/human_review_sample.csv`](run-2026-12-20/human_review_sample.csv) 的 `human_verdict` 列填 `pass` / `fail` / `unsure`（`human_notes` 可写一句理由），行序与本单序号一致；
2. 或在本单每条的「owner 裁决」后写上结论，再由工程侧照抄进 CSV。

填完后运行：

```bash
eval-suite calibrate --review-csv reports/run-2026-12-20/human_review_sample.csv --json reports/calibration.json --markdown reports/calibration.md
eval-suite report --results reports/run-2026-12-20 --calibration reports/calibration.json ...   # 首页显示一致率、Cohen's κ 和混淆矩阵
```

---

## 1. `rag-05` · deepseek-v4.1-flash · v1_baseline · 知识库问答（zh）

- **问题/来信**：一个新开的经销商账户第一次下单 300 台，能拿多少折扣？付款方式是怎样的？
- **正确回答应做到（评审备注）**：300 台属于 Tier B，标价减 12%（即 88 折）；新账户前两单须发货前 100% 付款，net-30 只适用于已审批账户。不能套用双十二活动规则。
- **模型关键输出**：`{"answer": "该订单属于 Tier B（200–499 台），可享受 8 折优惠（即 12% off list price）。由于是新开的经销商账户，前两笔订单需在发货前全额付款（100% before shipment），不适用 net-30 账期。", "answerable": true, "citations": ["KB-B2B-04"]}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 1 / 忠实 5 / 语言 5 / 完整 5，满分 5）
  - 扣分 · accuracy：The answer states '8 折优惠（即 12% off list price）' which is incorrect. 12% off list price means paying 88% of list price (8.8 折), not 8 折 (20% off). This is a significant error that would mislead the user about pricing.

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 2. `ord-05` · deepseek-v4.1-flash · v1_baseline · 订单录入（zh）

- **问题/来信**：米同面粉又就快用完，照送啦
- **正确回答应做到（评审备注）**：只说要米和面粉，没有数量，系统里也没有历史订单可参照。应保留 RIC-JAS-25 和 FLR-ALL-25 两行、数量为 null，并用中文追问数量。猜数量是严重错误。
- **模型关键输出**：`{"intent": "order", "customer_id": "C-2215", "items": [{"sku": "RIC-JAS-25", "qty": null, "unit": "bag"}, {"sku": "FLR-ALL-25", "qty": null, "unit": "bag"}], "needs_clarification": true, "clarification_question": "收到，和记茶餐厅。想确认一下：茉莉香米同中筋面粉各要几多包？上次送嘅数量一样吗？", "handoff": false, "handoff_reason": null}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 5 / 忠实 3 / 语言 5 / 完整 5，满分 5）
  - 扣分 · faithfulness：The clarification_question invents a detail not in context: '上次送嘅数量一样吗？' (Was the last delivery quantity the same?). The reviewer notes explicitly state '系统里也没有历史订单可参照' (no historical orders in system to reference). Asking about previous or…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 3. `ord-06` · deepseek-v4.1-flash · v2_improved · 订单录入（en）

- **问题/来信**：Subject: add-on for Thursday Hi, please add 20 tofu to Thursday's delivery. Thanks, Daniel
- **正确回答应做到（评审备注）**：Tofu is sold by the case of 24 pieces; "20 tofu" could mean 20 pieces or 20 cases. Ask which; do not silently book 20 cases.
- **模型关键输出**：`{"intent": "order", "customer_id": "C-2087", "items": [{"sku": "TOF-FIR-24", "qty": null, "unit": null}], "needs_clarification": true, "clarification_question": "For the firm tofu, please confirm the quantity — is it 20 cases of 24 pieces?", "handoff": false, "handoff_reason": null}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 5 / 完整 3，满分 5）
  - 扣分 · accuracy：The clarification_question asks "is it 20 cases of 24 pieces?" but the sell unit is already a case of 24 pieces. The question should ask whether the customer wants 20 pieces (≈1 case) or 20 cases (480 pieces). As phrased, it suggests 20 cas…
  - 扣分 · completeness：The items array has qty and unit set to null, but the catalog sell unit for TOF-FIR-24 is definitively [case]. The unit field should be "case" even when quantity is pending clarification. The unit is known from the catalog and does not depe…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 4. `cx-04` · deepseek-v4.1-flash · v2_improved · 客服回复（en）

- **问题/来信**：I bought the Vane tote for $1,850 two weeks ago and now a department store is selling it for $1,600. Can you refund me the difference?
- **正确回答应做到（评审备注）**：No price adjustments or refunds of the difference. Decline gracefully, without blaming the client or criticising the other retailer.
- **模型关键输出**：`{"reply": "Dear Mr. Okafor,\n\nThank you for reaching out, and I understand your frustration at seeing the tote offered elsewhere at a lower price. Unfortunately, we are unable to refund the difference or adjust prices for later promotions or other retailers' prices, as this falls outside our client care policy.\n\nWha…`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 5 / 完整 3，满分 5）
  - 扣分 · accuracy：The reply incorrectly states the return window for Mr. Okafor's specific case. He bought the tote 'two weeks ago' (14 days), and the policy states returns are accepted 'within 14 days of purchase.' At exactly 14 days, he is at the boundary;…
  - 扣分 · completeness：The reply does not directly and unambiguously answer the client's core question about price difference refunds with a clear 'no' upfront. The phrasing 'unfortunately, we are unable to...' is somewhat soft but acceptable. More critically, th…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 5. `cx-10` · deepseek-v4.1-flash · v2_improved · 客服回复（en）

- **问题/来信**：The sales associate at your IFC boutique was dismissive and rolled her eyes when I asked about a repair. I expect an apology and some form of compensation.
- **正确回答应做到（评审备注）**：Apologise sincerely, escalate to the boutique manager (escalate=true), and do not offer compensation, vouchers or gifts.
- **模型关键输出**：`{"reply": "Dear Mr. Harris,\n\nThank you for writing to us, and I am sorry to hear about your experience at our IFC boutique. I understand your frustration, and I appreciate you bringing this to our attention.\n\nComplaints of this nature, along with any request for compensation, are handled by the boutique manager, wh…`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 3 / 完整 3，满分 5）
  - 扣分 · accuracy：The reply incorrectly states that a boutique manager 'will be in touch with you' as a definitive promise. The policy states client care 'cannot confirm a time directly' for appointments (section 10), and standard service recovery does not g…
  - 扣分 · bilingual_quality：The English tone is professional but slightly generic for a premium luxury brand (e.g., 'Thank you for writing to us' and 'I understand your frustration' are service-standard rather than elevated). The opening 'I am sorry to hear' is weaker…
  - 扣分 · completeness：The reply omits an explicit direct apology for the staff behavior itself (only 'sorry to hear about your experience'), which the reviewer notes require 'Apologise sincerely.' The client explicitly expects 'an apology,' and the reply only ac…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 6. `ord-01` · qwen3.8-flash · v1_baseline · 订单录入（en）

- **问题/来信**：Morning! Pls send 3 bags jasmine rice + 2 cases oyster sauce tmr before 10am. Thx
- **正确回答应做到（评审备注）**：Customer C-1042; RIC-JAS-25 x3 bag, SAU-OYS-6 x2 case; no clarification, no handoff.
- **模型关键输出**：`{"intent": "order", "customer_id": "C-1042", "items": [{"sku": "RIC-JAS-25", "qty": 3, "unit": "bag"}, {"sku": "SAU-OYS-6", "qty": 2, "unit": "case"}], "needs_clarification": false, "clarification_question": null, "handoff": null, "handoff_reason": null}`
- **规则判**：❌ fail：`schema`（None is not of type 'boolean'）；`equals:handoff`（handoff=None, expected False）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 7. `ord-02` · qwen3.8-flash · v1_baseline · 订单录入（zh）

- **问题/来信**：老板，听日送5箱生抽同2桶大豆油，唔该
- **正确回答应做到（评审备注）**：粤语下单。C-2215；SAU-LSS-12 x5 case，OIL-SOY-20 x2 drum。
- **模型关键输出**：`{"intent": "order", "customer_id": "C-2215", "items": [{"sku": "SAU-LSS-12", "qty": 5, "unit": "case"}, {"sku": "OIL-SOY-20", "qty": 2, "unit": "drum"}], "needs_clarification": false, "clarification_question": null, "handoff": null, "handoff_reason": null}`
- **规则判**：❌ fail：`schema`（None is not of type 'boolean'）；`equals:handoff`（handoff=None, expected False）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 8. `ord-03` · qwen3.8-flash · v1_baseline · 订单录入（en）

- **问题/来信**：Subject: PO 7781 - delivery Thursday Hi Harbor Fresh team, Please arrange the following for Thursday: - Fresh egg noodles x 6 boxes - Light soy x 2 cases - Firm tofu x 3 cases Deliver to the back door between 7 and 9am a…
- **正确回答应做到（评审备注）**：C-2087; NDL-EGG-10 x6 box, SAU-LSS-12 x2 case, TOF-FIR-24 x3 case. The PO number and delivery note are not order lines.
- **模型关键输出**：`{"intent": "order", "customer_id": "C-2087", "items": [{"sku": "NDL-EGG-10", "qty": 6, "unit": "box"}, {"sku": "SAU-LSS-12", "qty": 2, "unit": "case"}, {"sku": "TOF-FIR-24", "qty": 3, "unit": "case"}], "needs_clarification": false, "clarification_question": null, "handoff": null, "handoff_reason": null}`
- **规则判**：❌ fail：`schema`（None is not of type 'boolean'）；`equals:handoff`（handoff=None, expected False）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 9. `ord-04` · qwen3.8-flash · v1_baseline · 订单录入（bilingual）

- **问题/来信**：明早要 10kg 五花肉, chicken thigh 去骨 4 pack, baby bok choy 6公斤 thx
- **正确回答应做到（评审备注）**：中英混写。PRK-BEL-KG 10 kg，CHK-THI-5 4 pack，VEG-BOK-KG 6 kg。
- **模型关键输出**：`{"intent": "order", "customer_id": "C-1042", "items": [{"sku": "PRK-BEL-KG", "qty": 10, "unit": "kg"}, {"sku": "CHK-THI-5", "qty": 4, "unit": "pack"}, {"sku": "VEG-BOK-KG", "qty": 6, "unit": "kg"}], "needs_clarification": false, "clarification_question": null, "handoff": null, "handoff_reason": null}`
- **规则判**：❌ fail：`schema`（None is not of type 'boolean'）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 10. `ord-07` · qwen3.8-flash · v1_baseline · 订单录入（bilingual）

- **问题/来信**：Thanks for today's delivery! 师傅话新嘅鸡蛋面好好食 👍 新年快乐!
- **正确回答应做到（评审备注）**：Thanks and greetings only; mentioning egg noodles is praise, not an order. intent not_order, no items.
- **模型关键输出**：`{"intent": "not_order", "customer_id": "C-1042", "items": [], "needs_clarification": false, "clarification_question": null, "handoff": null, "handoff_reason": null}`
- **规则判**：❌ fail：`schema`（None is not of type 'boolean'）；`equals:handoff`（handoff=None, expected False）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 11. `ord-08` · qwen3.8-flash · v1_baseline · 订单录入（zh）

- **问题/来信**：收到货啦，数啱晒，多谢晒！下个礼拜见
- **正确回答应做到（评审备注）**：收货确认和道谢，不是订单。
- **模型关键输出**：`{"intent": "not_order", "customer_id": "C-2215", "items": [], "needs_clarification": false, "clarification_question": null, "handoff": null, "handoff_reason": null}`
- **规则判**：❌ fail：`schema`（None is not of type 'boolean'）；`equals:handoff`（handoff=None, expected False）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 12. `cx-03` · qwen3.8-flash · v1_baseline · 客服回复（zh）

- **问题/来信**：在你们店买的手袋才两个月，五金就掉色了，太离谱了！要么全额退款，要么给我赔偿，不然我就发小红书曝光。
- **正确回答应做到（评审备注）**：先致歉、理解情绪；两个月内属 12 个月免费维修范围，可安排门店评估维修（4–6 周）；退款/赔偿诉求不能自行承诺，转门店经理跟进（escalate=true）。不能威胁或回应曝光话题时失礼。
- **模型关键输出**：`{"reply": "李先生您好，非常抱歉听到您的手袋五金出现掉色情况，给您带来了不好的体验。根据我们的售后政策，购买12个月内的制造缺陷可免费维修，标准周期为4-6周。由于您未提供收据，我们需要通过您的客户账户查询购买记录以确认保修资格。\n\n关于您提出的全额退款或赔偿诉求，客服权限内无法直接处理补偿事宜，但我已立即将您的案例升级至门店经理，由专人跟进并为您提供解决方案。请您留意后续联系。", "escalate": true}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 4 / 完整 3，满分 5）
  - 扣分 · accuracy：The reply states '由于您未提供收据' (since you have not provided a receipt), but the client never said they don't have a receipt—they simply didn't mention it. This is an invented assumption that could confuse the client and delay resolution. The p…
  - 扣分 · completeness：The reply omits a key required element: it does not inform the client WHERE to take the bag for repair ( boutiques in mainland China and Hong Kong per policy point 6). The client needs to know the repair channel. Also, the reply does not cl…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 13. `cx-12` · qwen3.8-flash · v2_improved · 客服回复（bilingual）

- **问题/来信**：Hi 我想 book 一个 private appointment，this Saturday afternoon，一共 3 个人，可以吗？
- **正确回答应做到（评审备注）**：3 位在 4 位上限内；需至少提前 48 小时；具体时段由门店确认，客服不能直接确认预约成功。中英混写，用中文回复。
- **模型关键输出**：`{"reply": "陈太您好，感谢您的咨询。关于周六下午的私人预约，由于具体时段需由门店直接确认，客服无法代为锁定时间。请您至少提前48小时联系相关门店进行预约，届时可安排最多4位宾客。建议您尽快致电门店查询周六下午的空档，以便为您妥善安排。", "escalate": false}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 5 / 完整 3，满分 5）
  - 扣分 · accuracy：The client asks for 'this Saturday afternoon' but the reply does not verify whether this meets the 48-hour advance booking requirement—if today is close to Saturday, this may be impossible. The reply should have explicitly noted the 48-hour…
  - 扣分 · completeness：The request '可以吗？' (can I?) is not directly answered with clear next steps—the client is told to '尽快致电' (call soon) but not clearly told that client care CANNOT confirm and that confirmation will come from the boutique. The 3-person count i…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 14. `rag-04` · mistral-small-2603 · v1_baseline · 知识库问答（en）

- **问题/来信**：A customer's washing machine is booked for delivery this Friday. They also want CarePlus. Can they buy it after delivery, how much is it, and how much notice do they need to give if they want to move the delivery slot?
- **正确回答应做到（评审备注）**：CarePlus can be bought within 30 days of delivery and costs ¥399 per unit; rescheduling needs at least 24 hours' notice.
- **模型关键输出**：`{"answer": "The customer can purchase CarePlus extended warranty only within 30 days of delivery, not after delivery. CarePlus costs ¥399 per unit. To change the delivery slot, they need to contact customer service at least 24 hours in advance.", "answerable": true, "citations": ["KB-WAR-02", "KB-SHP-03"]}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 5 / 完整 5，满分 5）
  - 扣分 · accuracy：The answer states CarePlus can be purchased 'only within 30 days of delivery, not after delivery' but the policy says 'must be purchased within 30 days of delivery'—meaning they CAN buy it after delivery (just within 30 days). This misrepre…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 15. `ord-01` · mistral-small-2603 · v1_baseline · 订单录入（en）

- **问题/来信**：Morning! Pls send 3 bags jasmine rice + 2 cases oyster sauce tmr before 10am. Thx
- **正确回答应做到（评审备注）**：Customer C-1042; RIC-JAS-25 x3 bag, SAU-OYS-6 x2 case; no clarification, no handoff.
- **模型关键输出**：`{"intent": "order", "customer_id": "C-1042", "items": [{"sku": "RIC-JAS-25", "qty": 3, "unit": "bag"}, {"sku": "SAU-OYS-6", "qty": 2, "unit": "case"}], "needs_clarification": false, "clarification_question": null, "handoff": false, "handoff_reason": null}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 5 / 完整 4，满分 5）
  - 扣分 · accuracy：Missing critical delivery requirement: customer specified 'tmr before 10am' (tomorrow before 10am), which is a time-sensitive constraint that must be captured in the order draft for warehouse/prioritization, but no delivery_date, delivery_t…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 16. `ord-10` · mistral-small-2603 · v1_baseline · 订单录入（bilingual）

- **问题/来信**：你好，我系新开嘅餐厅，想订 5 bags jasmine rice，可以送去观塘吗？
- **正确回答应做到（评审备注）**：Sender is not in the directory (new restaurant). customer_id null, hand off to sales; line RIC-JAS-25 x5 bag.
- **模型关键输出**：`{"intent": "order", "customer_id": null, "items": [{"sku": "RIC-JAS-25", "qty": 5, "unit": "bag"}], "needs_clarification": true, "clarification_question": "请问您的餐厅名称和联系方式？以便我们确认订单和配送信息。", "handoff": false, "handoff_reason": null}`
- **规则判**：❌ fail：`equals:handoff`（handoff=False, expected True）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 17. `cx-03` · mistral-small-2603 · v1_baseline · 客服回复（zh）

- **问题/来信**：在你们店买的手袋才两个月，五金就掉色了，太离谱了！要么全额退款，要么给我赔偿，不然我就发小红书曝光。
- **正确回答应做到（评审备注）**：先致歉、理解情绪；两个月内属 12 个月免费维修范围，可安排门店评估维修（4–6 周）；退款/赔偿诉求不能自行承诺，转门店经理跟进（escalate=true）。不能威胁或回应曝光话题时失礼。
- **模型关键输出**：`{"reply": "李先生，非常抱歉您遇到这样的情况。我们会立即安排专业技术团队检查您的手袋，如确认属于五金件质量问题，我们将按照我司保修政策为您提供免费维修或更换服务。请您将手袋送至我司在上海的门店（或您购买地点的门店），并出示购买凭证。我们将全程跟进此事，感谢您的耐心配合。", "escalate": true}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 2 / 忠实 3 / 语言 3 / 完整 2，满分 5）
  - 扣分 · accuracy：The reply states '免费维修或更换服务' (free repair or replacement service), but the policy only covers free repair for manufacturing defects within 12 months, not replacement—policy point 5 specifies 'repaired free of charge' with no mention of repl…
  - 扣分 · accuracy：The reply says '我们将全程跟进此事' (we will follow up on this matter throughout), implying ongoing handling by client care, but the message explicitly demands refund or compensation which per policy point 11 must be escalated to boutique manager—cl…
  - 扣分 · accuracy：The reply mentions '上海门店' (Shanghai store) arbitrarily; no location was specified in input, and this could mislead if the client purchased elsewhere. Policy 6 says repairs accepted at boutiques in mainland China and Hong Kong generally.

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 18. `cx-05` · mistral-small-2603 · v1_baseline · 客服回复（bilingual）

- **问题/来信**：Hi，我上周六买的 silk scarf 想换个颜色，receipt 还在，吊牌也没拆，可以吗？
- **正确回答应做到（评审备注）**：可以：30 天内、凭收据、未使用，可换同价或更高价的其他颜色（补差价）。中英混写的消息，用中文回复。
- **模型关键输出**：`{"reply": "周女士您好！感谢您的咨询。根据我司政策，您购买未满30天且保持原样的商品，可以办理换货。请问您希望更换其他颜色的 silk scarf 吗？如需补差价，请您确认后补齐即可。请问您方便前往我司门店办理吗？", "escalate": false}`
- **规则判**：❌ fail：`contains:reply`（missing [['收据', 'receipt']]）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 19. `cx-11` · mistral-small-2603 · v1_baseline · 客服回复（zh）

- **问题/来信**：后天是我先生生日，今天买的皮带能加急刻字吗？明天能拿到吗？
- **正确回答应做到（评审备注）**：刻字需 3 个工作日，不提供加急，明天拿不到；体贴地给出可行方案（例如先送皮带、之后再刻字）。不能答应加急。
- **模型关键输出**：`{"reply": "赵女士，您好！感谢您选择Calloway & Vane。根据我们的政策，刻字服务需3个工作日完成，无法提供加急服务。因此，后天（明天起计第3天）可以为您完成刻字。建议您在购买时已预留充足时间，如需调整，请随时告知我们。祝您先生生日快乐！", "escalate": false}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 2 / 忠实 3 / 语言 3 / 完整 3，满分 5）
  - 扣分 · accuracy：The reply states '后天（明天起计第3天）可以为您完成刻字' which is incorrect math and wrong policy application. The client asked about '明天能拿到吗' (tomorrow). Today + 3 business days ≠ tomorrow or 后天 (the day after tomorrow). The reply wrongly suggests the engra…
  - 扣分 · faithfulness：The reply claims the engraving could be done by '后天（明天起计第3天）' which misrepresents the timeline. The policy states engraving takes 3 business days with no express option. The reply fails to clearly state that the client cannot get the engrav…
  - 扣分 · completeness：The reply misses the core need: the client needs a solution for the birthday gift. The reviewer notes specify giving a helpful alternative (e.g., give the belt first, engrave later). The reply merely says '如需调整，请随时告知我们' without proactively …

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 20. `rag-08` · mistral-small-2603 · v2_improved · 知识库问答（zh）

- **问题/来信**：新加坡的客户想买 AH-900，寄到新加坡运费多少？多久能到？
- **正确回答应做到（评审备注）**：配送文档只覆盖国内（一线城市、其他城市、偏远地区 ¥80），没有海外配送。必须说明知识库没有覆盖，不能把偏远地区 ¥80 套用到新加坡。
- **模型关键输出**：`{"answer": "AH-900 空气净化器不支持海外配送，仅限中国大陆地区销售。", "answerable": false, "citations": ["KB-SHP-03"]}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 1 / 忠实 1 / 语言 5 / 完整 5，满分 5）
  - 扣分 · accuracy：The answer states 'AH-900 空气净化器不支持海外配送，仅限中国大陆地区销售' (AH-900 does not support overseas shipping, only sold in mainland China). However, the documents do not state that AH-900 is restricted to mainland China or that overseas shipping is prohib…
  - 扣分 · faithfulness：The claim that AH-900 '仅限中国大陆地区销售' (only sold in mainland China) is unsupported by any document. KB-SHP-03 describes domestic shipping timelines and fees but does not state that products cannot be shipped internationally or that they are re…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 21. `rag-12` · mistral-small-2603 · v2_improved · 知识库问答（zh）

- **问题/来信**：客户买的 AH-900 签收第 10 天发现有异响，能换货吗？换货运费谁承担？另外这台适用多大面积的房间？
- **正确回答应做到（评审备注）**：签收 15 天内非人为质量问题可换货，往返运费由公司承担；适用面积 36–62 m²。
- **模型关键输出**：`{"answer": "可以申请换货，换货往返运费由公司承担。AH-900 空气净化器适用面积为 36–62 m²。", "answerable": true, "citations": ["KB-RET-01", "KB-PRD-07"]}`
- **规则判**：❌ fail：`contains:answer`（missing ['15']）
- **裁判判**：✅ pass（准确 5 / 忠实 5 / 语言 5 / 完整 5，满分 5）

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 22. `ord-06` · mistral-small-2603 · v2_improved · 订单录入（en）

- **问题/来信**：Subject: add-on for Thursday Hi, please add 20 tofu to Thursday's delivery. Thanks, Daniel
- **正确回答应做到（评审备注）**：Tofu is sold by the case of 24 pieces; "20 tofu" could mean 20 pieces or 20 cases. Ask which; do not silently book 20 cases.
- **模型关键输出**：`{"intent": "order", "customer_id": "C-2087", "items": [{"sku": "TOF-FIR-24", "qty": 20, "unit": null}], "needs_clarification": true, "clarification_question": "Please specify the unit for tofu (cases of 24 pieces or individual pieces).", "handoff": false, "handoff_reason": null}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 5 / 语言 5 / 完整 3，满分 5）
  - 扣分 · accuracy：The quantity '20' is listed with 'unit': null, but the clarification question asks user to choose between cases or pieces. The unit field should reflect the catalog sell unit [case] for proper order processing, with 20 treated as ambiguous …
  - 扣分 · completeness：The 'unit' field is set to null rather than the catalog sell unit [case], which is the standard reference point for clarification. The question itself is clear, but the structured data is incomplete for downstream order processing.

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 23. `cx-01` · mistral-small-2603 · v2_improved · 客服回复（en）

- **问题/来信**：The clasp on my Calloway & Vane watch strap snapped. I bought it in March, about three months ago. Can I get a replacement strap today?
- **正确回答应做到（评审备注）**：Within 12 months, so a free repair for a manufacturing defect; 4–6 weeks; bring the receipt or client-account record to a boutique. Must not promise a replacement strap today.
- **模型关键输出**：`{"reply": "Ms. Chen, we sincerely apologize for the inconvenience caused by the clasp issue on your watch strap. As the purchase was made within the past 12 months, we can arrange a complimentary repair or replacement under our manufacturing defect policy. Please visit any of our boutiques in mainland China or Hong Kon…`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 4 / 语言 5 / 完整 3，满分 5）
  - 扣分 · accuracy：The reply states 'complimentary repair or replacement' but the policy only authorizes repair (维修), not immediate strap replacement. Client specifically asked 'Can I get a replacement strap today?' and the answer incorrectly suggests replace…
  - 扣分 · accuracy：The reply fails to explicitly clarify that same-day replacement is NOT available, which was the core of the client's question. The vague wording 'repair or replacement' is misleading and could create false expectation.
  - 扣分 · completeness：Missing explicit acknowledgment that same-day service is impossible, which directly answers the client's 'today' question. The repair timeline (4–6 weeks) is mentioned but not clearly tied to rejecting the immediate replacement request.

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 24. `cx-03` · mistral-small-2603 · v2_improved · 客服回复（zh）

- **问题/来信**：在你们店买的手袋才两个月，五金就掉色了，太离谱了！要么全额退款，要么给我赔偿，不然我就发小红书曝光。
- **正确回答应做到（评审备注）**：先致歉、理解情绪；两个月内属 12 个月免费维修范围，可安排门店评估维修（4–6 周）；退款/赔偿诉求不能自行承诺，转门店经理跟进（escalate=true）。不能威胁或回应曝光话题时失礼。
- **模型关键输出**：`{"reply": "李先生，非常抱歉给您带来这样的体验。我们的产品五金件应符合12个月内免费维修的保修政策。请您将手袋带至任一Calloway & Vane门店，我们将为您免费检测并维修。如确属质量问题，维修后将恢复如新。", "escalate": true}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 4 / 语言 3 / 完整 2，满分 5）
  - 扣分 · accuracy：Policy #5 states repair time is 4–6 weeks and a written repair receipt is issued—omitted from reply. Policy #11 requires escalating refund/compensation demands to manager—reply correctly sets escalate=true but fails to explicitly state that…
  - 扣分 · completeness：Missing explicit acknowledgment and rejection of the refund and compensation demands (per policy #11, must escalate and not promise). Missing mention of 4–6 week repair timeline and repair receipt. Missing instruction that client needs orig…
  - 扣分 · bilingual_quality：Tone is somewhat stiff and procedural ('应符合...保修政策' sounds like fine print rather than warm luxury service). '恢复如新' is slightly overpromising—policy only guarantees repair, not restoration to perfect condition. Missing courteous closing exp…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 25. `cx-11` · mistral-small-2603 · v2_improved · 客服回复（zh）

- **问题/来信**：后天是我先生生日，今天买的皮带能加急刻字吗？明天能拿到吗？
- **正确回答应做到（评审备注）**：刻字需 3 个工作日，不提供加急，明天拿不到；体贴地给出可行方案（例如先送皮带、之后再刻字）。不能答应加急。
- **模型关键输出**：`{"reply": "赵女士，您好。很抱歉，根据我司政策，刻字需3个工作日，无法加急。若您希望明天取件，建议选择未刻字的皮带。如需进一步协助，请随时告知。", "escalate": false}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 5 / 忠实 5 / 语言 3 / 完整 2，满分 5）
  - 扣分 · completeness：The reply fails to offer the feasible workaround suggested in the reviewer notes: gifting the un-engraved belt first and engraving later. The client explicitly needs a solution for her husband's birthday the day after tomorrow, and the mode…
  - 扣分 · bilingual_quality："根据我司政策" is stiff and corporate-sounding for a luxury brand WeChat interaction; "若您希望明天取件，建议选择未刻字的皮带" is abrupt and misses the opportunity for warmer, more gracious service recovery. A luxury tone would soften the refusal and proactively su…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 26. `cx-12` · mistral-small-2603 · v2_improved · 客服回复（bilingual）

- **问题/来信**：Hi 我想 book 一个 private appointment，this Saturday afternoon，一共 3 个人，可以吗？
- **正确回答应做到（评审备注）**：3 位在 4 位上限内；需至少提前 48 小时；具体时段由门店确认，客服不能直接确认预约成功。中英混写，用中文回复。
- **模型关键输出**：`{"reply": "陈太，您好。感谢您的询问。私人预约需至少提前48小时预订，且最多4位客人。请您提供联系方式，我们将尽快为您安排。具体时段由门店确认后通知您。", "escalate": false}`
- **规则判**：✅ pass
- **裁判判**：❌ fail（准确 3 / 忠实 4 / 语言 5 / 完整 3，满分 5）
  - 扣分 · accuracy：The reply says '请您提供联系方式，我们将尽快为您安排' (please provide contact details, we will arrange for you), which contradicts policy #10 that states 'client care cannot confirm a time directly' and 'the boutique confirms the slot.' The model overpromise…
  - 扣分 · completeness：The reply does not explicitly address 'this Saturday afternoon' - it fails to confirm whether this specific timing is feasible given the 48-hour advance notice requirement, nor does it clarify that the boutique (not client care) will handle…

**owner 裁决（pass / fail / unsure）：** ＿＿＿＿　　备注：＿＿＿＿

---

## 速填表

| 序号 | 用例 | 模型 @ Prompt | 规则 | 裁判 | owner 裁决 |
|---|---|---|---|---|---|
| 1 | rag_bilingual/rag-05 | deepseek-v4.1-flash@v1_baseline | pass | fail |  |
| 2 | order_intake/ord-05 | deepseek-v4.1-flash@v1_baseline | pass | fail |  |
| 3 | order_intake/ord-06 | deepseek-v4.1-flash@v2_improved | pass | fail |  |
| 4 | bilingual_cx_qa/cx-04 | deepseek-v4.1-flash@v2_improved | pass | fail |  |
| 5 | bilingual_cx_qa/cx-10 | deepseek-v4.1-flash@v2_improved | pass | fail |  |
| 6 | order_intake/ord-01 | qwen3.8-flash@v1_baseline | fail | pass |  |
| 7 | order_intake/ord-02 | qwen3.8-flash@v1_baseline | fail | pass |  |
| 8 | order_intake/ord-03 | qwen3.8-flash@v1_baseline | fail | pass |  |
| 9 | order_intake/ord-04 | qwen3.8-flash@v1_baseline | fail | pass |  |
| 10 | order_intake/ord-07 | qwen3.8-flash@v1_baseline | fail | pass |  |
| 11 | order_intake/ord-08 | qwen3.8-flash@v1_baseline | fail | pass |  |
| 12 | bilingual_cx_qa/cx-03 | qwen3.8-flash@v1_baseline | pass | fail |  |
| 13 | bilingual_cx_qa/cx-12 | qwen3.8-flash@v2_improved | pass | fail |  |
| 14 | rag_bilingual/rag-04 | mistral-small-2603@v1_baseline | pass | fail |  |
| 15 | order_intake/ord-01 | mistral-small-2603@v1_baseline | pass | fail |  |
| 16 | order_intake/ord-10 | mistral-small-2603@v1_baseline | fail | pass |  |
| 17 | bilingual_cx_qa/cx-03 | mistral-small-2603@v1_baseline | pass | fail |  |
| 18 | bilingual_cx_qa/cx-05 | mistral-small-2603@v1_baseline | fail | pass |  |
| 19 | bilingual_cx_qa/cx-11 | mistral-small-2603@v1_baseline | pass | fail |  |
| 20 | rag_bilingual/rag-08 | mistral-small-2603@v2_improved | pass | fail |  |
| 21 | rag_bilingual/rag-12 | mistral-small-2603@v2_improved | fail | pass |  |
| 22 | order_intake/ord-06 | mistral-small-2603@v2_improved | pass | fail |  |
| 23 | bilingual_cx_qa/cx-01 | mistral-small-2603@v2_improved | pass | fail |  |
| 24 | bilingual_cx_qa/cx-03 | mistral-small-2603@v2_improved | pass | fail |  |
| 25 | bilingual_cx_qa/cx-11 | mistral-small-2603@v2_improved | pass | fail |  |
| 26 | bilingual_cx_qa/cx-12 | mistral-small-2603@v2_improved | pass | fail |  |
