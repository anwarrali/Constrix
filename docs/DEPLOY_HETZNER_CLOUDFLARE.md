# نشر Constrix: Hetzner و Cloudflare و Google Play

```text
المتصفح ──> Cloudflare Pages        (الواجهة: https://<اسم-المشروع>.pages.dev)
المتصفح / التلفون ──> https://<IP-السيرفر>.sslip.io ──> Caddy ──> سيرفر Hetzner
                                                           ├─ backend  (FastAPI)
                                                           ├─ worker   (IFC، الفهرسة، الوكيل الذكي)
                                                           └─ db       (Postgres + pgvector)
```

- **ما في داعي لدومين.** الـ API بياخد عنوان مجاني من sslip.io مبني على الـ IP تبع السيرفر، مثلًا `https://203-0-113-5.sslip.io`. هاد العنوان بيدل على السيرفر لحاله، وCaddy بيجيب شهادة HTTPS وبيجددها لحاله.
- **الواجهة على Cloudflare Pages** بعنوان مجاني `https://<اسم-المشروع>.pages.dev`.
- الصور والتقارير والصوتيات محفوظة في Docker volumes على السيرفر، وما بتنمسح لما ننشر نسخة جديدة.
- في نسخة احتياطية يومية لقاعدة البيانات والملفات (الساعة 3:30 الفجر)، ونسخة كمان قبل كل نشر.
- إذا اشتريتِ دومين بعدين، في قسم آخر الملف بيشرح كيف ننقل عليه.

الملفات:

| الملف | شو بيعمل |
|---|---|
| `docker-compose.prod.yml` | الخدمات على السيرفر |
| `deploy/Caddyfile` | مدخل HTTPS للـ API |
| `deploy/production.env.example` | قالب الإعدادات (النسخة الحقيقية `deploy/production.env` ما بتنرفع على git) |
| `deploy/setup-server.sh` | تجهيز السيرفر مرة وحدة |
| `deploy/init-env.sh` | إنشاء ملف الإعدادات، مع كلمة سر قاعدة البيانات و SECRET_KEY وعنوان الـ API |
| `deploy/deploy.sh` | سحب آخر كود، نسخة احتياطية، بناء، تشغيل، وفحص الصحة |
| `deploy/compose.sh` | `docker compose` للسيرفر بالإعدادات الصح |
| `deploy/backup.sh` | النسخ الاحتياطي (وطريقة الاسترجاع مكتوبة أوله) |
| `frontend/public/_headers` | إعدادات الكاش لـ Cloudflare Pages |
| `frontend/public/privacy.html` | سياسة الخصوصية (Google Play بيطلبها) |
| `mobile_app/tool/create-upload-key.ps1` | مفتاح توقيع التطبيق لـ Google Play (مرة وحدة) |
| `mobile_app/tool/build-release.ps1` | بناء ملف `.aab` للرفع على Google Play |

---

## 0. الحسابات اللي لازم تفتحيها (عليكِ إنتِ)

| الحساب | التكلفة | ليش |
|---|---|---|
| **Hetzner Cloud** (console.hetzner.cloud) | حوالي 4–6 يورو بالشهر | السيرفر. أحيانًا بيطلبوا تحقق من الهوية، فافتحيه بكير. |
| **Cloudflare** (dash.cloudflare.com) | مجاني | الواجهة على Pages. |
| **Google Play Console** (play.google.com/console) | 25 دولار مرة وحدة | نشر التطبيق. التحقق من الهوية بياخد من يوم لكم يوم. |
| **Firebase** (console.firebase.google.com) | مجاني | عندك مشروع أصلًا للإشعارات، بس لازم نضيف التطبيق بالاسم الجديد (الخطوة 9). |
| **OpenAI** (platform.openai.com) | حسب الاستخدام | عندك أصلًا. |
| **Gmail** لإرسال الإيميلات | مجاني | كلمة سر تطبيق (App password) لإيميلات الدعوة واستعادة كلمة السر. |

ومفتاح SSH على جهازك. إذا ما عندك، شغّلي هاد بـ PowerShell (اضغطي Enter على كل الأسئلة):

```powershell
ssh-keygen -t ed25519
```

بعدها اعرضي المفتاح العام وانسخيه:

```powershell
Get-Content $HOME\.ssh\id_ed25519.pub
```

## 1. إنشاء السيرفر

في Hetzner Cloud: **Add Server**
- Location: Falkenstein أو Nuremberg أو Helsinki
- Image: **Ubuntu 24.04**
- Type: **x86 (Intel/AMD)** بـ 2 معالج و 4GB رام على الأقل (مثل CX22 أو CX23، حسب اللي معروض). 8GB أريح إذا الميزانية بتسمح.
- Networking: خلي **Public IPv4** مفعّل (بنحتاجه للعنوان).
- SSH key: الصقي المفتاح العام من الخطوة 0.
- Name: `constrix`

انسخي الـ IP تبع السيرفر.

## 2. تجهيز السيرفر (مرة وحدة)

من PowerShell على جهازك، وإنتِ بمجلد المشروع:

```powershell
scp deploy/setup-server.sh root@SERVER_IP:/root/
```

```powershell
ssh root@SERVER_IP "bash /root/setup-server.sh"
```

السكربت بيحدّث النظام، وبينزّل Docker، وبيضيف swap، وبيسكّر الفايروول إلا SSH و HTTP و HTTPS، وبيعمل مستخدم اسمه `deploy`، وبيركّب النسخ الاحتياطي اليومي.

## 3. نزّلي الكود على السيرفر

الريبو خاص، فبنعطي السيرفر مفتاح قراءة بس (Deploy key):

```powershell
ssh deploy@SERVER_IP
```

وعلى السيرفر:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```

انسخي الناتج، وروحي على GitHub: الريبو ← **Settings ← Deploy keys ← Add deploy key**. الصقيه وخلي "Allow write access" **مش محدد**.

بعدها على السيرفر:

```bash
git clone git@github.com:anwarrali/smart_construction_platform.git ~/constrix
cd ~/constrix
git checkout <اسم الفرع اللي بدنا ننشره>
bash deploy/init-env.sh
```

`init-env.sh` بيطبع عنوان الـ API، مثلًا `https://203-0-113-5.sslip.io`. احفظيه، بنحتاجه للواجهة وللتطبيق.

## 4. الواجهة على Cloudflare Pages

لازم نعرف عنوان الواجهة قبل ما نعبّي إعدادات السيرفر، فبنعملها هلأ.

**Workers & Pages ← Create ← Pages ← Connect to Git** ← اختاري الريبو:
- Project name: مثلًا `constrix`. العنوان رح يكون `https://constrix.pages.dev` (إذا الاسم مأخوذ، Cloudflare بيعطيكِ اسم قريب، وهو اللي بنستخدمه).
- Production branch: الفرع اللي بدنا ننشره
- Framework preset: **None**
- Root directory: `frontend`
- Build command: `npm run build`
- Build output directory: `dist`
- Environment variables:
  - `VITE_API_BASE_URL` = `https://<عنوان-الـAPI>/api/v1`
  - `VITE_FIREBASE_API_KEY` و `VITE_FIREBASE_AUTH_DOMAIN` و `VITE_FIREBASE_PROJECT_ID` و `VITE_FIREBASE_MESSAGING_SENDER_ID` و `VITE_FIREBASE_APP_ID` و `VITE_FIREBASE_VAPID_KEY`: نفس القيم اللي في `frontend/.env` المحلي

Node بينقرأ من `frontend/.nvmrc`، وخيار `legacy-peer-deps` من `frontend/.npmrc`، فما في داعي تضبطيهم بإيدك.

سياسة الخصوصية بتكون على `https://<اسم-المشروع>.pages.dev/privacy.html`.

## 5. عبّي الإعدادات

على السيرفر:

```bash
nano deploy/production.env
```

عبّي كل `CHANGE_ME`:
- `FRONTEND_URL` و `CORS_ORIGINS`: عنوان Pages من الخطوة 4، بدون `/` بالآخر.
- `OPENAI_API_KEY` و `FCM_PROJECT_ID`.
- الإيميل (Gmail):
  1. بحساب Google: **Security ← 2-Step Verification** لازم يكون مفعّل.
  2. **Security ← App passwords**: اعملي كلمة سر اسمها Constrix وانسخي الـ 16 حرف.
  3. `SMTP_HOST=smtp.gmail.com`، و `SMTP_USERNAME` و `SMTP_FROM_EMAIL` = إيميل الـ Gmail، و `SMTP_PASSWORD` = الـ 16 حرف بدون مسافات.
- `BOOTSTRAP_ADMIN_*` لأول تشغيل بس.

`API_HOST` و `BACKEND_URL` و `POSTGRES_PASSWORD` و `SECRET_KEY` معبّيين من `init-env.sh`، ما تغيّريهم.

ملف Firebase service account، انسخيه من جهازك (PowerShell):

```powershell
scp backend/secrets/fcm-service-account.json deploy@SERVER_IP:~/constrix/backend/secrets/
```

## 6. أول نشر

على السيرفر:

```bash
bash deploy/deploy.sh --no-pull
```

أول بناء بياخد كم دقيقة. لما يطلع "API is healthy" جرّبي من جهازك (أول مرة ممكن ياخد دقيقة لحد ما تطلع شهادة HTTPS):

```powershell
curl.exe https://<عنوان-الـAPI>/health
```

## 7. أول دخول

1. افتحي عنوان Pages وادخلي بحساب الـ BOOTSTRAP_ADMIN.
2. غيّري كلمة السر.
3. على السيرفر، فضّي الأربع متغيرات `BOOTSTRAP_ADMIN_*` في `deploy/production.env` وشغّلي `bash deploy/deploy.sh --no-pull`.
4. اعملي حساب تجريبي (مثلًا مهندس موقع بمشروع فيه بيانات) لمراجعين Google Play. بنحتاج إيميله وكلمة سره بالخطوة 10.

---

## 8. مفتاح توقيع التطبيق (مرة وحدة، على جهازك)

```powershell
powershell -ExecutionPolicy Bypass -File mobile_app\tool\create-upload-key.ps1
```

بيعمل مجلد `constrix-keys` بمجلد المستخدم فيه المفتاح وكلمة سره. **خدي منه نسخة على فلاشة أو Google Drive خاص.** إذا ضاع، Google بتقدر تبدّله بس بياخد أيام.

## 9. Firebase بالاسم الجديد للتطبيق

اسم التطبيق الثابت على Google Play هو **`ps.constrix.app`** (ما بيتغير أبدًا).

1. Firebase console ← مشروعك ← **Project settings ← Your apps ← Add app ← Android**.
2. Android package name: `ps.constrix.app`، و App nickname: `Constrix`.
3. نزّلي `google-services.json` الجديد وحطيه مكان القديم في `mobile_app/android/app/`.

لحد ما تعملي هاد، التطبيق بيشتغل عادي بس **بدون إشعارات على التلفون**، والبناء بيطبع تحذير.

## 10. بناء التطبيق ورفعه على Google Play

على جهازك، بعد ما يشتغل السيرفر:

```powershell
powershell -ExecutionPolicy Bypass -File mobile_app\tool\build-release.ps1 -ApiBaseUrl https://<عنوان-الـAPI>/api/v1
```

الملف بيطلع في `mobile_app\build\app\outputs\bundle\release\app-release.aab`.

في Play Console:
1. **Create app**: الاسم Constrix، النوع App، مجاني.
2. **App content** (لازم كلها تخلص قبل النشر):
   - Privacy policy: `https://<اسم-المشروع>.pages.dev/privacy.html`
   - App access: اختاري إنه في أجزاء بتحتاج دخول، وحطي إيميل وكلمة سر الحساب التجريبي من الخطوة 7.
   - Ads: لا. Content rating: عبّي الاستبيان. Target audience: 18+.
   - Data safety: التطبيق بيجمع الاسم والإيميل، والصور والملفات، والتسجيلات الصوتية، ومحتوى المستخدم. كله مشفّر أثناء النقل، وما بينباع، والمستخدم بيقدر يطلب الحذف (رابط: `.../privacy.html#delete`).
3. **Store listing**: وصف قصير وطويل، أيقونة 512×512، صورة 1024×500، وصورتين شاشة على الأقل من التلفون.
4. **Test and release ← Closed testing**: ارفعي ملف `.aab`، وضيفي إيميلات **12 شخص على الأقل** (لازم يكونوا حسابات Google). هاد شرط على الحسابات الشخصية الجديدة: لازم الـ 12 يضلوا مشتركين **14 يوم متواصل** قبل ما تقدري تطلبي النشر العام.
5. بعد الـ 14 يوم: **Apply for production**.

قبل كل رفع جديد، زيدي الرقم بعد `+` في `mobile_app/pubspec.yaml` (مثلًا `1.0.0+1` بتصير `1.0.1+2`).

---

## التحديثات بعد هيك

- **الواجهة:** أي push على الفرع بيبني وبينشر لحاله على Cloudflare Pages.
- **الباك إند:** بعد الـ push، على السيرفر:

```bash
cd ~/constrix && bash deploy/deploy.sh
```

- **التطبيق:** ابني من جديد بالخطوة 10 وارفعي على Play.

## أوامر مفيدة على السيرفر

```bash
alias dc='bash ~/constrix/deploy/compose.sh'
dc ps                    # حالة الخدمات
dc logs -f backend       # لوج الباك إند
dc logs -f worker        # لوج الـ worker
dc logs -f caddy         # لوج HTTPS (إذا الشهادة ما طلعت)
dc restart backend       # إعادة تشغيل
ls -lh /var/backups/constrix   # النسخ الاحتياطية
free -h                  # الذاكرة
```

## حدود لازم نعرفها

- **عنوان الـ API مربوط بالـ IP.** إذا حذفتِ السيرفر وعملتِ واحد جديد بـ IP جديد، بيتغير العنوان، ولازم نغيّره بـ Cloudflare Pages ونبني التطبيق من جديد. فما تحذفي السيرفر، وإذا بدك تكبّريه استخدمي **Rescale** بنفس السيرفر.
- **حجم الملف الأقصى 95MB.**
- **على سيرفر 4GB** بيشتغل ملف IFC واحد بنفس الوقت (`IFC_MAX_CONCURRENT_PROCESSING=1`).
- **النسخ الاحتياطية على نفس السيرفر.** هاد بيحمي من خطأ في البيانات، بس مش من ضياع السيرفر نفسه. قبل العرض بننزّل نسخة على جهازك.

## بعدين: لو اشتريتِ دومين

1. حطي الدومين على Cloudflare.
2. **Zero Trust ← Networks ← Tunnels ← Create a tunnel** ← Cloudflared ← Docker، وانسخي التوكن اللي بعد `--token`. Public hostname: `api.<domain>` ← HTTP ← `backend:8000`.
3. في `deploy/production.env`: `PUBLIC_EDGE=tunnel`، و `CLOUDFLARE_TUNNEL_TOKEN=<التوكن>`، و `BACKEND_URL=https://api.<domain>`.
4. `bash deploy/deploy.sh --no-pull`، وبعدها غيّري `VITE_API_BASE_URL` بـ Pages، وابني التطبيق من جديد.

مع الـ tunnel ما في ولا بورت مفتوح للويب، وبيصير حد حجم الملف 100MB (حد Cloudflare المجاني).
