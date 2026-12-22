# تدقيق الأوفلاين والخصوصية — EVO AI

**النتيجة:** PASS لرفض Python الاتصالات البعيدة عندما يكون Offline مفعلاً، وPASS لبقاء Ollama adapter loopback-only. PASS لوجود تشفير AES-GCM اختياري للبيانات الشخصية بعد الإغلاق النظيف وزر حذف شامل مع تأكيد مزدوج. **محدود**: البيانات تكون plaintext أثناء التشغيل، ملفات النماذج غير مشفرة، والمحو best-effort. لا يوجد Windows installer مولّد أو inference حي مختبر.

## ما راجعناه

| المجال | النتيجة | الملاحظات |
|---|---|---|
| التهيئة | PASS | ضبط متغيرات الخصوصية والحارس قبل Qt؛ Offline افتراضي ON. |
| API Ollama | PASS | قبول loopback فقط للـchat/tags/embed/pull/delete. pull/delete بعد إجراء صريح. |
| DNS/socket | PASS مع Offline ON | منع DNS والـsocket الخارجي في عملية Python؛ اختبارات Offline ON/OFF ورفض host خارجي. |
| Ollama المنفصلة | محدود | عملية مستقلة عن حارس Python؛ الـruntime المُدار يحدد loopback و`OLLAMA_NO_CLOUD=1`. pull يتطلب اختيار المستخدم. |
| مصادر scanner | مراجعة يدوية لازمة | روابط catalog وpip/build/runtime و`urllib` local API تظهر للـscanner؛ شرح مواقعها أدناه. |
| telemetry | PASS في التطبيق | لا SDK تحليلات أو endpoint سحابي للدردشة. Ollama منفصلة عن الحارس ويجب مراجعة إعداداتها. |
| التخزين at-rest | PASS محدود | AES-256-GCM + scrypt عند إغلاق نظيف، unlock بكلمة المرور، واستعادة marker بعد الانقطاع. DB plaintext أثناء الجلسة؛ النماذج مستثناة. |
| حذف الملف الشخصي | PASS محدود | تأكيدان و`DELETE`, إيقاف العامل/المحرك قبل best-effort wipe. يبين التطبيق إذا بقيت ملفات مقفلة. لا ضمان forensic wipe أو حذف نماذج خدمة خارجية. |
| Windows/real model | NOT TESTED | إعدادات البناء والـworkflow موجودة؛ لا Setup.exe أو Ollama/model integration run. |

## مواقع اتصالات الشبكة

`backend/ollama.py` موضع HTTP الوحيد لعمليات runtime ويقبل loopback حصراً. `backend/runtime_manager.py` يجرب TCP على loopback فقط. روابط `models.json` بيانات ترخيص ومصدر ولا تجلبها الواجهة. `install.sh`/`install.bat` و`build/windows/build.ps1` تستخدم الإنترنت فقط إذا شغّلها المستخدم/المطور للتثبيت أو البناء. السكربت يجلب runtime Ollama المثبت الإصدار ويتحقق من SHA-256. هذه ليست حركة التطبيق بعد تثبيته. لذا قد يعيد scanner ساكناً exit غير صفري رغم وجود تفسيرات لهذه النداءات.

عند Offline ON، لا تسمح عملية Python إلا loopback. عند OFF يرفع التطبيق الحارس ويعرض تحذيراً؛ تظل واجهة Ollama محصورة محلياً. pull للنموذج يجري بواسطة Ollama بعد الضغط والتأكيد، ولا يحصل pull عند startup أو أثناء الاختبارات.

## حدود التشفير والحذف

ملف archive الشخصي يستخدم مكتبة `cryptography` الموثوقة. عبارة المرور لا تُحفظ؛ تُطلب قبل فك البيانات. تشفير كامل بيانات المستخدم يجري عند الإغلاق النظيف فقط؛ ما يزال SQLite عارياً أثناء التشغيل. إذا انهار التطبيق قد تبقى الملفات plaintext، وتظهر علامة استعادة. ملفات النماذج لا تُشفر لتجنب نسخ كبيرة. خيار الحذف يكتب فوق الملفات بجهد واحد قبل إزالتها، لكن SSD/swap/snapshots يمكنها الاحتفاظ ببقايا.

## الاختبارات

آخر suite بعد ميزات البيانات والواجهة: **68 passed, 2 skipped**. التخطي لاختباري Ollama حيّين، لعدم وجود خدمة Ollama ووزن محلي في sandbox؛ لم يُنزّل runtime/model. اختبارات الشبكة تستخدم loopback test server؛ اختبارات التخزين والـRAG/الذاكرة/التشفير والحذف آلية. اختبار PySide6 offscreen وسموك UI wizard/privacy نُفذ على Linux.

لم يُختبر تنصيب نظيف Windows، inference حقيقي، حركة عملية Ollama child خارج sandbox، أو offline كامل على Windows. المستخدم وافق على محاولة البناء، لكن local execution وhandoff بقيا غير متاحين بعد إعادة تشغيل Manus desktop؛ لم تُنقل ملفات ولم يبدأ أي runtime/model download. تظل هذه متطلبات قبل الإصدار، كما هو موضح في [WINDOWS_TEST_REPORT.md](WINDOWS_TEST_REPORT.md) و[REAL_INTEGRATION_TESTS.md](REAL_INTEGRATION_TESTS.md).
