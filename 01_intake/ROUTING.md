---
id: NF-ROUTING
type: routing
title: Request routing table
description: Bilingual signals, mode hints and map IDs selected for a request.
tags: [routing, intake]
---
# Request routing

The runtime reads this table as the live routing source. Add a row to teach NeuroForge v2 a new route; do not duplicate playbook content here.

| Signals | Mode hint | Maps |
|---|---|---|
| plan, design, architecture, feature, implement, improve, rewrite, refactor, build, fix feature, معماری, طراحی, قابلیت, پیاده, بازنویسی, بهبود, بساز | full_engineering | `NF-03`, `NF-04`, `NF-05`, `NF-06` |
| bug, error, crash, fail, traceback, debug, root cause, regression, باگ, خطا, کرش, رفع, دیباگ, کار نمی‌کند | debug | `NF-07`, `NF-03`, `NF-05`, `NF-06` |
| report, review, inspect, status, audit, explain, read-only, گزارش, بررسی, وضعیت, بازبینی, تحلیل کن | report | `NF-04`, `NF-08`, `NF-10` |
| security, secret, auth, permission, vulnerability, امنیت, رمز, توکن, آسیب‌پذیری, احراز هویت | any | `NF-05`, `NF-06`, `NF-08` |
| frontend, ui, ux, css, react, page, responsive, accessibility, رابط کاربری, صفحه, فرانت, ظاهر | any | `NF-05`, `NF-06`, `NF-08` |
| api, backend, database, sql, model, migration, بک‌اند, دیتابیس, وب‌سرویس, مهاجرت | any | `NF-04`, `NF-05`, `NF-08` |
| test, verify, quality, coverage, check, تست, تایید, تأیید, تضمین کیفیت, بررسی نهایی | any | `NF-06`, `NF-05` |
| deploy, release, capacity, cost, runbook, infrastructure, استقرار, انتشار, هزینه, ظرفیت, سرور | any | `NF-06`, `NF-08`, `NF-11` |
| product, requirements, ecommerce, store, cafe, restaurant, fintech, payment, booking, crm, booking, محصول, فروشگاه, کافه, رستوران, پرداخت, رزرو, نیازمندی | any | `NF-03`, `NF-08`, `NF-09` |
| memory, decision, adr, handover, remember, حافظه, تصمیم, تحویل, ثبت کن | any | `NF-10` |
| research, compare technology, new idea, benchmark, تحقیق, فناوری, مقایسه, ایده | any | `NF-08`, `NF-11` |
| studio, mcp, cli, integration, compatibility, کاپیلبیلیتی, استودیو, اتصال | any | `NF-12`, `NF-13` |
| dsi, deep source intelligence, source code reading, repository, external repo, source code, code reading, code graph, architecture reconstruction, feature discovery, capability transfer, reverse engineer, سورس کد, کدخوانی, مخزن, مهندسی معکوس, کشف قابلیت, انتقال قابلیت, گراف کد | any | `NF-14` |
| pesm, precision engineering, safe modification, minimal change, preserve behavior, change scope, production safe, existing users, edit project, edit this, add feature, modify feature, fix bug, refactor, تغییر ایمن, ویرایش پروژه, اضافه کن, اصلاح کن, بدون شکستن, کاربران فعلی | any | `NF-15` |
| aeaf, anti-fixation, adaptive exploration, stuck, repeated failure, same error, exploration, alternative strategy, try another approach, hypothesis, stagnation, گیر کرده, تکرار خطا, بن‌بست, راه جایگزین, فرضیه | any | `NF-16` |
| pxi, product experience intelligence, product experience, product completeness, product audit, ux, usability, pagination, infinite scroll, lazy loading, virtualization, startup time, file manager, file explorer, multi-message, concurrent users, chat, message, scroll, speed, workflow, تجربه محصول, کامل بودن محصول, اسکرول, صفحه بندی, سرعت باز شدن, فایل منیجر, همزمان, چند پیام, چت, پیام | any | `NF-17` |
| ere, evolution, release engineering, backward compatibility, forward compatibility, api versioning, breaking change, contract adapter, schema evolution, database migration, expand and contract, blue-green, canary, rolling deployment, zero-downtime, rollback, deprecation, sunset, feature flag, client compatibility, سازگاری, نسخه بندی, تغییر ناسازگار, مایگریشن, تکامل نرم افزار, انتشار بدون قطعی, برگشت, منسوخ, پرچم ویژگی, وب هوک | any | `NF-04`, `NF-05`, `NF-06`, `NF-18` |
