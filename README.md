# HEB-CAL

אפליקציית Flask ללוח שנה עברי עם CRUD לאירועים אישיים.

## התקנה לבית עם Docker

בלי Python על המחשב. מתאים ללינוקס ול-Windows. התמונה יורדת מוכנה מ-`ghcr.io/pilpel1/heb-cal` — לא בונים אותה אצלכם. צריך Docker שכבר מותקן ורץ: בלינוקס Docker Engine עם Compose (`docker compose version` עובד), וב-Windows [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/).

התמונה שנבנית ב-GitHub היא `linux/amd64` (מחשב רגיל, ו-Windows על מעבד כזה). Raspberry Pi ומחשב ARM לא נכללים בגרסה הזו.

היומן נפתח על המחשב הזה: `http://127.0.0.1:5000`. אין סיסמה חדשה. Tailscale, אם משתמשים בו, נשאר על המחשב — לא בתוך Docker.

הסקריפט בודק ש-Docker רץ, יוצר `.env` עם `SECRET_KEY` אקראי אם אין קובץ (המפתח לא מודפס), מושך את התמונה, ומעלה את האפליקציה ואת התזכורות. אם יש בוט, אחרי זה עורכים `TELEGRAM_BOT_TOKEN` ב-`.env` ומריצים `docker compose up -d`.

### Linux

```bash
git clone https://github.com/pilpel1/HEB-CAL.git
cd HEB-CAL
chmod +x install.sh
./install.sh
```

אחרי אתחול המחשב:

- אם יש `sudo` ויש `docker.service`, נוצרת יחידת systemd בשם `heb-cal.service`. היא עולה אחרי Docker ומריצה `docker compose up -d`. גם קונטיינר שנעצר ביד חוזר בהפעלה הבאה.
- בלי `sudo`, או ב-Docker rootless / בלי systemd, נשארת המדיניות `restart: unless-stopped` מ-`docker-compose.yml`. Docker מחזיר קונטיינר שלא נעצר ביד, בתנאי ש-Docker עצמו עולה עם המחשב.

### Windows

בלי Git: ב-GitHub לחצו Code → Download ZIP, חלצו, ולחצו פעמיים על `Install.bat`.

עם Git:

```powershell
git clone https://github.com/pilpel1/HEB-CAL.git
cd HEB-CAL
.\Install.bat
```

אפשר גם, מתוך התיקייה:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

אחרי כניסה למשתמש (לא לפני שמישהו מתחבר ל-Windows):

- משימה ב-Task Scheduler בשם `HEB-CAL` מפעילה את Docker Desktop אם הוא כבוי, מחכה לו, ומריצה `docker compose up -d`.
- אם אין כבר הפעלה אוטומטית, הסקריפט מוסיף את Docker Desktop לכניסה למשתמש.
- קונטיינר שרץ ולא נעצר ביד חוזר גם דרך `restart: unless-stopped`, ברגע שהמנוע של Docker עלה.

לוג קצר של העלייה אחרי אתחול: `logs\boot.log`.

### עדכון

בתיקייה של `docker-compose.yml`:

```bash
docker compose pull && docker compose up -d
```

זו אותה פקודה שהמסך «עדכון גרסה» מראה בהתקנת Docker.

### התמונה ב-GitHub (פעם אחת, לבעל המאגר)

`.github/workflows/docker.yml` בונה ודוחף ל-`ghcr.io/pilpel1/heb-cal` בעלייה ל-`main`, בתג `v*.*.*`, ובפרסום Release. ההתחברות היא `GITHUB_TOKEN` עם הרשאת `packages: write`. אין סוד נוסף להגדיר ב-Actions.

חבילה חדשה ב-GHCR נוצרת פרטית. פעם אחת: GitHub → הפרופיל → Packages → `heb-cal` → Package settings → Change visibility → Public. בלי זה `docker pull` מהבית נכשל.

אחרי מיזוג של `1.0.6` צריך גם תג `v1.0.6` (Release ב-GitHub) כדי שמסך «עדכון גרסה» יראה אותה. ה-workflow לא יוצר את ה-Release בעצמו.

## דרישות

- Python 3.12+
- מאומת בפיתוח על Ubuntu ב־`WSL2`
- אמור לעבוד גם על Windows עם `venv` תקין ו־Python תואם

## סביבת הרצה

הפרויקט פותח ונבדק בפועל מתוך `WSL`/`Linux`, וזה מסלול הפיתוח המומלץ כרגע.

- ברמת הקוד אין כאן תלות מהותית בלינוקס, ולכן ההתקנה אמורה לעבוד גם על Windows.
- ההבדל העיקרי הוא בפקודות של הסביבה הווירטואלית ובנתיבי הקבצים.
- בפיתוח השוטף של הפרויקט הזה אנחנו מתמקדים ב־`WSL`, ולכן הדוגמאות במסמך משתמשות בפקודות Linux.
- כן אפשר לפתוח את הממשק מהדפדפן של Windows מול שרת שרץ ב־`WSL`.

## התקנה

ב־`WSL` / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

ב־Windows:

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

## קונפיגורציה

צור קובץ `.env` לפי `.env.example`.

דוגמה:

```env
DATABASE_PATH=data/calendar.db
SECRET_KEY=change-me-before-production
FLASK_DEBUG=1
TELEGRAM_BOT_TOKEN=
REMINDER_TIMEZONE=Asia/Jerusalem
REMINDER_DEFAULT_TIME=09:00
REMINDER_POLL_SECONDS=45
BOT_TOKEN=
HEB_CAL_RESTART_COMMAND=
HEB_CAL_UPDATE_MODE=auto
HEB_CAL_GITHUB_REPO=
HEB_CAL_GITHUB_TOKEN=
HEB_CAL_UPDATE_AUTOCHECK=1
```

`TELEGRAM_BOT_TOKEN` הוא הטוקן היחיד שה-worker קורא. `BOT_TOKEN` נשאר שמור ולא בשימוש. לא לשמור טוקן אמיתי בגיט. `HEB_CAL_GITHUB_TOKEN`, אם צריך אותו למאגר פרטי, נשאר רק ב-`.env`.

## הרצה

ב־`WSL` / Linux:

```bash
source .venv/bin/activate
python -m flask --app app run --with-threads
```

או:

```bash
source .venv/bin/activate
python app/main.py
```

ב־Windows, השתמש באותן פקודות הרצה אחרי אקטיבציה דרך:

```bash
.venv\Scripts\activate
```

## תזכורות

בטופס האירוע מסמנים «תזכורת», בוחרים מתי (כולל «אחר»), ואת מי להזכיר. אנשים מנוהלים ב־`/settings` באזור «משתמשים» — טבלה אחת, עם מתגים לתזכורות ולמשמרות.

כרטיסי ההגדרות מתקפלים. כל כרטיס נפתח ונסגר לבד, והמצב נשמר במכשיר הזה. בלי בחירה קודמת פתוח רק «עדכון גרסה». קישור כמו `/settings#settings-reminders` פותח את הכרטיס של המשתמשים.

### חיבור לטלגרם (מהיומן)

אין צורך להריץ שום דבר במחשב. מישהו בבית (מנהל המשפחה) כבר הגדיר את הבוט פעם אחת.

1. בטלגרם פותחים את הבוט של המשפחה ושולחים `/start`.
2. הבוט משיב במזהה צ׳אט מספרי. מעתיקים אותו.
3. ביומן: הגדרות → משתמשים. מדביקים את המספר בשדה «מזהה צ׳אט» של האדם המתאים, ושומרים.

אפשר להשאיר את השדה ריק. בלי מספר התזכורת תופיע רק בדפדפן כשהלוח פתוח.

הגדרת הבוט עצמו (פעם אחת, למי שמתקין את היומן בבית) מתוארת ב«Worker» למטה. זה לא חלק מהחיבור היומיומי.

אימייל גוגל על משתמש הוא אופציונלי. השדה נשאר בהגדרות (זהות ומיפוי JWT של Access). כרטיסי עוזר AI מוסתרים כברירת מחדל — ראו סעיף MCP. אם מגיעה כותרת `Cf-Access-Authenticated-User-Email` (Cloudflare Access), האפליקציה יודעת למפות אותה למשתמש עם אותו אימייל. בלי הכותרת אין שינוי, ואין מסך התחברות — זה רק הכנה, לא נעילה. פירוט Access למנהל: בסעיף MCP למטה.

אירוע בלי שעה נחשב כ־`REMINDER_DEFAULT_TIME` (ברירת מחדל 09:00) באזור `REMINDER_TIMEZONE` (ברירת מחדל `Asia/Jerusalem`). בסדרה חוזרת התזכורת נשלחת לכל מופע (כולל מרווח N: כל שבועיים, כל 3 חודשים וכו׳; טבלת `reminder_sends`, לפי תאריך המופע). אותו offset ואותם כללים כמו באירוע חד-פעמי. חישוב המועד הבא הוא `occurrence_start` ב־`app/reminders/schedule.py`.

### Worker (טלגרם)

```bash
python scripts/reminder_worker.py
```

סבב אחד בלי לולאה: `python scripts/reminder_worker.py --once`.

רק מופע אחד: נעילת `fcntl` ב-`data/reminder_worker.lock`. מופע שני כותב לוג ויוצא (קוד 75). כשל Telegram 409 מ-`getUpdates` (שני worker-ים על אותו בוט) נרגע ב-backoff, לא בלולאה צפופה.

כל 30–60 שניות (ברירת מחדל 45) ה-worker שולח תזכורות שהמועד שלהן עבר ועדיין לא נשלחו, דרך Bot API. אותה לולאה עונה ל־`/start` עם מזהה הצ׳אט. איך מחברים משתמש מהיומן — בסעיף «חיבור לטלגרם» למעלה.

אותו תהליך מושך גם יומן גוגל (אם חיברתם כתובת iCal בהגדרות), בערך כל 15 דקות (`GCAL_SYNC_SECONDS`, ברירת מחדל 900).

### יומן גוגל (חד-כיווני)

בהגדרות, «חיבור ליומן גוגל»: מדביקים את הכתובת הסודית בפורמט iCal (בלי חשבון Google Cloud ובלי OAuth). אפשר כמה יומנים, עם שם וצבע. «סנכרן עכשיו» מושך מיד. אירוע שהגיע מגוגל אי אפשר לערוך כאן.

הכתובת נשמרת רק בבסיס. היא לא נכתבת ללוג, לא חוזרת לממשק (אחרי שמירה רואים מסכה), ולא שמים כתובת אמיתית בגיט.

בלי טלגרם מריצים רק את סנכרון היומן:

```bash
python scripts/gcal_sync_worker.py
```

סבב אחד: `python scripts/gcal_sync_worker.py --once`.

החלון הוא בערך חצי שנה אחורה וקצת יותר משנה קדימה (`GCAL_SYNC_PAST_DAYS` / `GCAL_SYNC_FUTURE_DAYS`). אירוע ישן יותר שנמשך בעבר נשאר. סנכרון דו-כיווני (מכאן אל גוגל) לא כלול — הוא דורש OAuth.

<a id="mcp"></a>

### עוזר AI (MCP)

כרטיסי ההגדרות «חיבור לעוזר AI» ו«חיבור עם אישור גישה» מוסתרים כברירת מחדל. אין מתג במסך למשתמש הקצה. השרת, המפתחות האישיים, לקוחות OAuth והחיבורים הקיימים ממשיכים לעבוד. להחזיר את המסכים: `HEB_CAL_AI_SETTINGS_UI=1` ב-`.env` והפעלה מחדש של התהליך (או של קונטיינר ה-web). Cloudflare Access, Bypass, Tailscale, פורטים, JWT, DCR, CIMD, פקודות Docker/hook ומשתני סביבה — כאן, למנהל הלוח.

#### מפתחות אישיים

כשהמסך מוצג, «חיבור לעוזר AI»: מפתח אישי לכל אדם ולכל מכשיר. הוא מוצג פעם אחת בלבד, ובמסד נשמר רק ה-hash שלו. המפתח משויך לאדם כדי לנהל אותו (בעלים, שימוש אחרון, ביטול). העוזר רואה ועורך את כל אירועי הבית, לא רק של האדם הזה. ברירת המחדל היא קריאה בלבד; כתיבה בוחרים במפורש. המפתח פוקע אחרי 30 יום בלי שימוש. כל בקשת פרוטוקול שהשרת קיבל מחדשת את הספירה, גם אם הכלי החזיר שגיאה (למשל מפתח לקריאה שניסה לכתוב). בקשה שנדחתה — מפתח לא תקף, או שגיאת פרוטוקול — לא מחדשת. אפשר גם תאריך סופי. ביטול מהטבלה, ומחיקת המשתמש מבטלת את המפתחות שלו. עד 10 מפתחות פעילים לאדם.

השרת הוא `POST /mcp` על אותה כתובת של הלוח. אין תהליך נוסף ואין פורט נוסף. המפתח תקף רק בנתיב הזה, לא בשאר ה-API. אירוע שהגיע מגוגל נשאר לקריאה בלבד גם עם מפתח כתיבה. משמרת אפשר ליצור, לעדכן ולמחוק עם אותם כלי אירוע (`is_shift`, `shift_person_id`, `shift_label`). `end_time` אופציונלי (HH:MM) ב-`create_event` / `update_event` (בעדכון חלקי אפשר לשים או לכבות עם `null`), ומוחזר ב-`list_events` / `search_events` / `get_event`. בלי `time` אי אפשר `end_time`. באותו יום סיום לפני התחלה נדחה; אם `end_date` מאוחר יותר — לילה מותר.

בחלון המפתח יש לשונית לכל תוכנה. [Cursor](https://cursor.com/docs/mcp/install-links) ו-[VS Code](https://code.visualstudio.com/api/extension-guides/ai/mcp) מקבלים כפתור התקנה; המפתח נמצא רק בקישור של הכפתור, בדפדפן, ולא בכתובת של הלוח. ההעתקה שלהם משאירה את המפתח במשתנה `HEB_CAL_MCP_KEY`. ב-Claude Desktop אין כפתור כזה: הקטע הוא ל-`claude_desktop_config.json` דרך [`mcp-remote`](https://www.npmjs.com/package/mcp-remote) (צריך Node), והמפתח נשמר בתוך הקובץ.

#### OAuth 2.1 (למנהל הלוח)

OAuth 2.1 בתוך אותה אפליקציה (אין שירות נפרד). מקור ציבורי: `HEB_CAL_PUBLIC_ORIGIN=https://hebcal.corcos.app` (HTTPS, בלי נתיב; http רק ל-localhost). לא נלקח מ-Host ולא מ-X-Forwarded. מופע אחר (`naom-naama.corcos.app`) חייב ערך אחר ומסד נתונים משלו — טוקן/קוד/refresh של האחד נדחים בשני. מפתחות `hcal_…` ממשיכים לעבוד.

גילוי: `GET /.well-known/oauth-protected-resource`, `…/mcp`, `GET /.well-known/oauth-authorization-server`. אישור משתמש: `GET/POST /oauth/authorize` (נשאר מאחורי Access). טוקן/ביטול: `POST /oauth/token`, `POST /oauth/revoke`. PKCE S256 חובה. אין רישום לקוח דינמי פתוח (אין DCR/CIMD) — כשהמסך מוצג, יוצרים לקוח בהגדרות. בלי `HEB_CAL_PUBLIC_ORIGIN` תקין אין גילוי ואין טוקנים; במסך (אם מוצג) מופיע «פנו למנהל הלוח», לא שם המשתנה.

#### Cloudflare Access ו-Bypass (למנהל הלוח)

**פעם אחת, ידנית, ב-Cloudflare Access.** האפליקציה לא משנה את זה. `one.dash.cloudflare.com` מפנה אל `https://dash.cloudflare.com/one/` וזורק את `?to=`, ולכן הקישור שעדיין פותח את רשימת האפליקציות אחרי בחירת החשבון הוא:

[אפליקציות Access](https://dash.cloudflare.com/?to=/:account/one/access-controls/apps)

1. פתחו את הקישור ובחרו את החשבון.
2. **Create new application**.
3. **Self-hosted and private**, ואז **Add public hostname**.
4. אותו מארח של הלוח. בשדה Path כתבו נתיב מדויק אחד לכל אפליקציה (בלי `*`, בלי סלאש נוסף). נתיב מדויק גובר על האפליקציה של כל האתר.
5. מדיניות חדשה: **Action** = Bypass, **Include** = Everyone.
6. **Create**. שאר האתר נשאר באפליקציה הקיימת, בלי Bypass.

נתיבים שצריכים Bypass **בעתיד** (האפליקציה לא משנה Access חיה):

- `mcp` — `POST /mcp`
- `.well-known/oauth-protected-resource`
- `.well-known/oauth-protected-resource/mcp`
- `.well-known/oauth-authorization-server`
- `oauth/token`
- `oauth/revoke`

**לא** Bypass ל-`oauth/authorize`. מסך האישור נשאר מאחורי Access, עם JWT חתום (`Cf-Access-Jwt-Assertion`) שממופה ל-`users.google_email` במופע הזה. ב-.env: `CF_ACCESS_ISSUER` (למשל `https://your-team.cloudflareaccess.com`) ו-`CF_ACCESS_AUD`.

בלי Bypass ל-`/mcp` לקוח מהענן נעצר במסך ההתחברות. הנתיב ציבורי אחרי Bypass, וההגנה היא המפתח או טוקן OAuth. מומלץ rate limiting על הנתיבים האלה. בקשות Bypass לא נרשמות בלוג של Access. אין לשים מפתח או סוד בכתובת.

#### אילו עוזרים מתחברים

**מהמחשב.** עובד גם כשהלוח חשוף רק ב-Tailscale, אם המכשיר באותה רשת:

- [Cursor](https://cursor.com/docs/mcp)
- [Claude Desktop](https://claude.com/docs/third-party/claude-desktop/configuration) דרך [mcp-remote](https://www.npmjs.com/package/mcp-remote)
- [Claude Code](https://code.claude.com/docs/en/mcp)
- [VS Code / GitHub Copilot](https://code.visualstudio.com/docs/copilot/chat/mcp-servers)
- [Gemini CLI](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md)
- [Cline](https://github.com/cline/cline/blob/main/docs/mcp/mcp-overview.mdx)
- [Windsurf](https://docs.devin.ai/windsurf/plugins/cascade/mcp)
- [LM Studio](https://lmstudio.ai/docs/app/mcp)

**מהענן.** רק אם הלוח ציבורי דרך Cloudflare ויש Bypass לנתיב `/mcp`. מופע שחשוף רק ב-Tailscale לא מגיע אליהם:

- [Grok](https://docs.x.ai/grok/connectors) (מחבר ב-grok.com) ו[ה-API](https://docs.x.ai/developers/tools/remote-mcp)
- [Microsoft Copilot Studio](https://learn.microsoft.com/en-us/microsoft-copilot-studio/mcp-add-existing-server-to-agent)
- [מחבר הענן של Claude](https://claude.com/docs/connectors/custom/remote-mcp). כותרת קבועה היא [בטא](https://claude.com/docs/connectors/building/authentication) ולא זמינה לכל חשבון

**אפליקציית Gemini** (gemini.google.com, לא Gemini CLI): אין כפתור חיבור ישיר ואין deep link רשמי לשרת בית. ב-Connected Apps מזינים את כתובת `/mcp`. בלי DCR פתוח אצלנו: Advanced → Client ID ו-Secret שנוצרו בהגדרות, ו-Redirect URI **מדויק** שגוגל מציגים. החיבור לא נבדק עדיין מול Gemini; הזמינות תלויה בחשבון גוגל. דרישות שגוגל מפרסמים כיום: חשבון Google אישי (לא עבודה/בית ספר), גיל 18+, ארה״ב, Keep Activity, וממשק באנגלית — לא להניח שזה זמין לכל בית. אין כאן תהליך אימות אפליקציה אצל גוגל. [מדריך משתמש](https://support.google.com/gemini/answer/17209137), [OAuth 2.1 של Connected Apps](https://developers.google.com/connected-apps/mcp/oauth).

- [Gemini CLI](https://github.com/google-gemini/gemini-cli/blob/main/docs/tools/mcp-server.md) נשאר עם מפתח אישי.
- [ChatGPT](https://developers.openai.com/api/docs/guides/custom-mcp-server): האפשרויות הרשמיות הן OAuth, או בלי אימות. אין מפתח אישי, ואין כאן לקוח רשום ל-ChatGPT. לקוחות OAuth אחרים (Cursor, Claude, Grok, Copilot) לא דורשים את אותו מסלול Gemini; אל תניחו שהם «מאומתים» או חסומים בגלל סטטוס Gemini.

### התראות בדפדפן

כשהאפליקציה פתוחה (אנדרואיד או מחשב) היא שואבת את `GET /api/reminders/due` ומציגה `Notification`. זה לא עובד כשהדפדפן סגור. Web Push ברקע דורש HTTPS ו־PWA ומיועד להתווסף אחר כך על אותו payload (`title`, `body`, `tag`), בלי לשנות את חישוב ה-offset.

## עדכון גרסה

הגרסה המותקנת כתובה ב-`VERSION` (למשל `1.0.0`). יומן קצר בעברית: `CHANGELOG.md`. «יש עדכון» נקבע לפי release או tag ב-GitHub, לא לפי הקובץ המקומי. תג של גרסה נראה כמו `v1.2.0` או `1.2.0`, והשורות הראשונות בגוף ה-release הן מה שמופיע במסך.

בהגדרות רואים את הגרסה, כפתור «בדוק עדכונים», ואם יש חדשה — המספר, עיקרי השינויים, וכפתור אחד: «עדכן עכשיו». בדיקה אוטומטית פעם ביום (אפשר לכבות עם `HEB_CAL_UPDATE_AUTOCHECK=0`) מדליקה נקודה כתומה על גלגל השיניים. הנקודה לא מתקינה כלום.

### מי יכול ללחוץ

כל מי שכבר משתמש בלוח של הבית הזה. אין סיסמה נפרדת לעדכון. «בדוק עדכונים» ו«עדכן עכשיו» נשלחים עם אסימון שנשמר בעוגייה של הדפדפן (CSRF), כדי שאתר אחר לא יוכל ללחוץ במקומכם. אי אפשר לשלוח מהבקשה פקודת מסוף, נתיב, או טוקן — השרת מתעלם מהם. הפקודה עצמה נשארת ב-`.env`.

### מה קורה בלחיצה על «עדכן עכשיו»

נפתח תהליך נפרד, והוא נשאר בחיים גם כשהאפליקציה יורדת. המסך בהגדרות שואל כל שנייה וחצי איפה זה עומד, ומרענן כשנגמר.

1. גיבוי של קובץ ה-SQLite לתיקייה `backups/` (אפשר להחליף עם `HEB_CAL_BACKUP_DIR`).
2. הורדת התג מ-GitHub ב-HTTPS, ומעבר אליו. רק אם אין שינויים מקומיים בקוד שבמעקב, ורק אם התג הוא המשך ישיר (fast-forward). אין `reset --hard`. קובץ לא-מעקב שלא קיים בתג לא חוסם; אם הוא ידרוס קובץ מהגרסה החדשה — ההודעה מציינת את הקובץ.
3. `pip install -r requirements.txt`
4. מיגרציות (אותן מיגרציות שרצות בהפעלה).
5. הפעלה מחדש לפי `HEB_CAL_RESTART_COMMAND`.
6. בדיקה ש-`HEB_CAL_HEALTH_URL` עונה, ושהגרסה שם היא הגרסה החדשה.

אם משהו נכשל אחרי שכבר נגענו בקוד או במסד: חוזרים לקומיט הקודם, מתקינים שוב את החבילות הישנות, עוצרים את האפליקציה, משחזרים את מסד הנתונים מהגיבוי, ומפעילים מחדש. במסך מופיעה הודעה בעברית. הגיבוי נשאר בתיקייה גם כשהחזרה הצליחה.

ההורדה לא משתמשת ב-remote של git (לפעמים שמור בו טוקן בכתובת). היא פונה אל `https://github.com/owner/name.git`. עותק shallow (`git clone --depth 1`) נחסם — בהתקנה (כולל מופע נוסף) עושים clone מלא, בלי `--depth`. לא משנים את חסימת ה-shallow בעדכון.

בשרת הבית שמים `FLASK_DEBUG=0`. רילודר של פיתוח קם באמצע החלפת קבצים ומבלבל את הבדיקה.

### שרת בבית עם systemd (venv, בלי Docker)

יחידות **systemd --user** (לא system). רצות כמשתמש של הריפו, עולות אחרי אתחול דרך `loginctl enable-linger`, והעדכון מהממשק עושה `systemctl --user` בלי סיסמת sudo. אין כלל sudoers. המאזין הציבורי הוא `{מופע}-web.socket` על הפורט הקיים של המופע (`HEB_CAL_PORT` / `data/instance.env`) — בלי פורט TCP שני ובלי סריקה. Flask יורש את ה-fd (`LISTEN_FDS`) דרך `scripts/run_web.py`. הריסטארט אחרי עדכון מפעיל מחדש רק web+worker; ה-socket נשאר, והחיבורים החדשים ממתינים בתור במקום connection-refused. עצירה ואז הפעלה מפוצלת הייתה הורגת את תהליך העדכון לפני שה-web עלה שוב. תהליך העדכון עצמו רץ מחוץ ליחידת ה-web (`systemd-run --user --unit=<מופע>-update-job`).

**שדרוג חד-פעמי ל-socket:** המעבר הראשון מגרסה בלי יחידת socket (עד 1.0.28) יכול להיות עם ניתוק קצר — Cloudflare עלול להחזיר 502 כי התהליך הישן כורך את הפורט לבד. אחרי שה-socket פעיל, עדכונים הבאים: המבקרים ממתינים בזמן הריסטארט. זרם SSE פתוח ו-POST באמצע **לא** מובטחים (התהליך נעצר אחרי כמה שניות). החיבור החדש ממתין; הבקשה הישנה עלולה להיחתך.

פעם אחת, מתוך ריפו ב-clone מלא (בלי `--depth 1`; עם `.venv` ו-`.env`):

```bash
chmod +x scripts/install_services.sh scripts/restart.sh
# לרשת/Tailscale: HEB_CAL_BIND_HOST=0.0.0.0 ב-.env
./scripts/install_services.sh
```

הסקריפט כותב ל-`~/.config/systemd/user/` את `heb-cal-web.socket`, `heb-cal-web.service` ו-`heb-cal-worker.service` (ברירת מחדל; מופע בשם אחר — אותן סיומות). מפעיל linger, עוצר תהליכי flask/reminder_worker ישנים של הריפו הזה, ומעלה את ה-socket ואז את השירותים. השם והפורט נשמרים ב-`data/instance.env` (לא בגיט). אידמפוטנטי — אפשר להריץ שוב אחרי שינוי פורט או נתיב. בוט טלגרם אופציונלי: בלי `TELEGRAM_BOT_TOKEN` ה-worker נשאר למעלה (סנכרון גוגל) ולא נכנס ללולאת restart. העדכון מהממשק מריץ `install_services.sh --units-only` (כותב/מפעיל יחידות בלי עצירה) ואז ריסטארט של web+worker בלבד.

```bash
systemctl --user status heb-cal-web.socket heb-cal-web.service heb-cal-worker.service
journalctl --user -u heb-cal-web -u heb-cal-worker -f
systemctl --user restart heb-cal-web.service heb-cal-worker.service
```

לוגים ב-journald, לא ב-`logs/`. `scripts/restart.sh` נשאר `HEB_CAL_RESTART_COMMAND` — כשיש יחידות הוא מפעיל רק את היחידות של **המופע הזה**.

חזרה להרצה ידנית:

```bash
systemctl --user disable --now heb-cal-web.socket heb-cal-web.service heb-cal-worker.service
rm -f ~/.config/systemd/user/heb-cal-web.socket ~/.config/systemd/user/heb-cal-web.service ~/.config/systemd/user/heb-cal-worker.service
systemctl --user daemon-reload
# אופציונלי: sudo loginctl disable-linger "$USER"
```

אחר כך אפשר `HEB_CAL_RESTART_COMMAND=scripts/restart.sh` ו-nohup כמו למטה. לא להריץ את היחידות האלה ליד `docker compose` על אותו פורט.

### מופע נוסף למשפחה אחרת

אותו שרת בית יכול להריץ כמה יומנים עצמאיים: כל משפחה בתיקיית clone משלה, עם `.venv`, SQLite, פורט, ויחידות systemd משלה. אופציונלי טוקן בוט טלגרם נפרד. לא מעתיקים `data/` ולא את `.env` ממופע קיים.

clone מלא בלבד — בלי `--depth 1`. עותק shallow נחסם בעדכון מהממשק; החסימה הזו נשארת כמו שהיא.

```bash
git clone https://github.com/pilpel1/HEB-CAL.git ~/heb-cal-family2
cd ~/heb-cal-family2
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
# מחליפים SECRET_KEY. TELEGRAM_BOT_TOKEN רק אם יש בוט למשפחה הזו.
chmod +x scripts/install_services.sh scripts/restart.sh
./scripts/install_services.sh --tailscale-serve
```

בלי `--name`: אם `heb-cal` כבר מותקן לתיקייה אחרת, הסקריפט בוחר `heb-cal2` (ואז `heb-cal3`…) ופורט TCP פנוי מ-5001. `--name` / `--port` אם רוצים לקבוע במפורש. הוא לא דורס יחידות ששייכות לתיקייה אחרת.

`--tailscale-serve` מוסיף מיפוי HTTPS חדש ל-`localhost:<פורט>` על פורט פנוי מ-10000 (לא 443 ולא 8443, ובלי לגעת במיפויים קיימים). בסוף מודפסת כתובת כמו `https://homeserver.tailnet.ts.net:10001`. אם Serve נכשל, היחידות כבר מותקנות ומודפסת הפקודה הידנית.

גישה למשפחה השנייה — לא לאותו פורט של הראשונה:

1. בקונסולת Tailscale: Machines → המחשב של השרת → **Share** למשתמש של המשפחה השנייה (Device sharing).
2. ב-ACL של ה-tailnet מגבילים את המשתמש הזה לפורט ה-HTTPS של המופע שלו בלבד. דוגמה עם grants:

```json
{
  "grants": [
    {
      "src": ["family2@example.com"],
      "dst": ["autogroup:self"],
      "ip": ["10001"]
    }
  ]
}
```

מחליפים את האימייל ואת `10001` בפורט ש-`install_services.sh` הדפיס. בלי השורה הזו המשתמש השיתופי עלול לראות גם שירותים אחרים על אותו מחשב. המופע הראשון נשאר על היחידות `heb-cal-web.socket` / `heb-cal-web` / `heb-cal-worker` ופורט 5000. מופע בשם אחר (למשל `gisim` עם `--name gisim`) מקבל יחידות ופורט משלו; העדכון מהממשק נוגע רק בהן. לא משנים את cloudflared ואת Access.

### שרת בבית, בלי systemd (nohup)

`scripts/restart.sh` בריפו. כתובת ופורט מ-`HEB_CAL_BIND_HOST` / `HEB_CAL_PORT` (ברירת מחדל `127.0.0.1:5000`). בלי סודות. אם כבר יש עותק מקומי של הקובץ, מעבירים אותו הצידה (`mv scripts/restart.sh scripts/restart.sh.local`) ומגדירים את הכתובת ב-`.env`.

```env
HEB_CAL_RESTART_COMMAND=scripts/restart.sh
HEB_CAL_BIND_HOST=0.0.0.0
HEB_CAL_PORT=5000
```

`chmod +x scripts/restart.sh` אם חסר סיביות הרצה. נתיב שמתחיל ב-`/` (למשל `/home/you/HEB-CAL/scripts/restart.sh`) נשאר כמו שהוא. נתיב יחסי כמו `scripts/restart.sh` מחובר לשורש הפרויקט בזמן הריצה, לא לפי התיקייה שממנה הפעלתם את פלאסק.

הסקריפט חייב לצאת אחרי שהתהליכים עלו. הוא לא נשאר בחזית. כשיש יחידות systemd הוא משתמש בהן; אחרת הוא הורג קודם תהליכים ישנים של הריפו הזה (pidfile, ואז `pgrep` לפי נתיב) ורק אז מפעיל מחדש. כשהעדכון משחזר גיבוי הוא מריץ את אותה פקודה עם `HEB_CAL_UPDATE_ACTION=stop` — אז רק עוצר. אחר כך היא רצה שוב בלי המשתנה הזה ומעלה את האפליקציה ואת worker התזכורות.

### מאגר פרטי

```env
HEB_CAL_GITHUB_REPO=owner/name
HEB_CAL_GITHUB_TOKEN=טוקן-קריאה
```

בלי טוקן משתמשים ב-API הציבורי. הטוקן נשלח רק ככותרת ל-GitHub ול-`git fetch`, לא כארגומנט בשורת הפקודה, ולא נכתב לקובץ המצב או ללוג.

### Docker, או סקריפט משלכם

ההתקנה עצמה מתוארת ב«הרצה ב-Docker» למטה. `HEB_CAL_RESTART_COMMAND` הוא להרצה בלי Docker.

`HEB_CAL_UPDATE_MODE=auto` בוחר `docker` אם קיים `/.dockerenv` או ש-`HEB_CAL_DOCKER=1`. אחרת `git`. ב-`docker compose` המצב קבוע על `docker`.

במצב Docker המסך לא עושה checkout. אם יש גרסה חדשה הוא מראה:

```text
docker compose pull && docker compose up -d
```

אפשר אחר כך לחבר סקריפט. `HEB_CAL_UPDATE_HOOK` הוא נתיב מלא לקובץ ניתן להרצה, בלי רווחים ובלי ארגומנטים (ארגומנטים שמים בתוך הסקריפט). הממשק רק מפעיל את הקובץ הזה, אחרי גיבוי, עם משתנה `HEB_CAL_TARGET_VERSION`. הפקודה עצמה לא מגיעה מהדפדפן.

```env
HEB_CAL_UPDATE_MODE=hook
HEB_CAL_UPDATE_HOOK=/home/you/HEB-CAL/scripts/update-hook.sh
```

במצב `docker` עם hook מוגדר מופיעים גם המשפט על `docker compose` וגם הכפתור, שמריץ את הסקריפט.

`HEB_CAL_UPDATE_MODE=off` משאיר את מספר הגרסה ומכבה את העדכון.

## הרצה ב-Docker

התקנה מוכנה לבית (מושכת תמונה, בלי לבנות מהקוד): «התקנה לבית עם Docker» למעלה. הפקודות כאן הן להרצה ידנית מתוך העותק.

אותה תמונה רצה על שרת בית, על Windows (Docker Desktop), או על ענן קטן. צריך Docker עם Compose. אין צורך ב-Python על המארח, ואין צורך בפורט פתוח לאינטרנט.

בתוך הקונטיינר האפליקציה מאזינה על `0.0.0.0:5000`. על המארח הפורט נפתח רק על `127.0.0.1` (`HEB_CAL_BIND_HOST` / `HEB_CAL_PORT` ב-`.env.example`).

```bash
cp .env.example .env
```

ב-Windows (PowerShell): `copy .env.example .env`.

עורכים את `.env`: מחליפים את `SECRET_KEY`. `TELEGRAM_BOT_TOKEN` רק אם יש בוט. `BOT_TOKEN` נשאר ריק — ה-worker לא קורא אותו. `HEB_CAL_RESTART_COMMAND` נשאר ריק בהתקנת Docker. `DATABASE_PATH` נשאר `data/calendar.db` (התיקייה שמחוברת לקונטיינר, לא נתיב של Windows).

```bash
docker compose up -d --build
```

בדפדפן על אותו מחשב: `http://127.0.0.1:5000`.

הפקודה מעלה שני תהליכים מאותה תמונה:

- `web` — האפליקציה.
- `reminder` — תזכורות טלגרם, תפריט הבוט, וסנכרון יומן גוגל. בלי טלגרם משאירים את `TELEGRAM_BOT_TOKEN` ריק; הסנכרון של היומן ממשיך.

`scripts/gcal_sync_worker.py` הוא אותו סנכרון בלי טלגרם. הוא לא עולה כברירת מחדל, כי `reminder` כבר מריץ אותו. רק בית שלא רוצה את תהליך התזכורות מפעיל את הפרופיל, ואז לא משאירים את `reminder` רץ (אחרת היומן נמשך פעמיים):

```bash
docker compose stop reminder
docker compose --profile gcal up -d --no-deps gcal
```

אחרי שינוי ב-`.env`: `docker compose up -d`.

### גיבוי

עוצרים, מעתיקים את `data/` (קובץ ה-SQLite וגם `-wal` / `-shm` אם קיימים), ומפעילים. הפקודה הזו עובדת גם בלינוקס וגם ב-Windows:

```bash
docker compose stop
docker compose cp web:/app/data ./data-backup
docker compose start
```

אם יש הרשאת קריאה על התיקייה במארח, אפשר גם להעתיק את `data/` ידנית אחרי `docker compose stop`. `logs/` הוא טקסט שאפשר למחוק כשהקונטיינרים כבויים. `backups/` שמור לגיבוי שירוץ מתוך הקונטיינר.

### עדכון

בקונטיינר המצב הוא `HEB_CAL_UPDATE_MODE=docker`. המסך לא מושך git ולא קורא ל-`HEB_CAL_RESTART_COMMAND`. בהגדרות מופיע רק «פנו למנהל הלוח» — בלי פקודת שרת. מנהל הלוח מריץ בתיקייה של `docker-compose.yml`:

```bash
docker compose pull && docker compose up -d
```

התמונה היא `ghcr.io/pilpel1/heb-cal:latest`. לפני העדכון מעתיקים את `data/` כמו בגיבוי. אם `pull` נכשל כי החבילה ב-GitHub עדיין לא ציבורית, מעדכנים מהקוד: `git pull` ואז `docker compose up -d --build`.

### Tailscale

Tailscale מותקן על המארח (המחשב, שרת הבית, או הענן) — לא בתוך הקונטיינר, ואין sidecar בקומפוז. משאירים את `HEB_CAL_BIND_HOST=127.0.0.1` כדי לא לפרסם פורט. מחשב אחר באותו tailnet מגיע למארח; HTTPS דרך `tailscale serve` הוא צעד נפרד על המארח אחר כך, ולא חלק מההתקנה הזו.

## מצב נוכחי

- בסיס הנתונים הוא SQLite מקומי. טבלאות התזכורות נוצרות בהפעלה אם הן חסרות.
- ממשק הווב פעיל.
- שליחת טלגרם רצה רק כשמפעילים את ה-worker, עם `TELEGRAM_BOT_TOKEN`.
- קבצי Alembic היסטוריים כרגע לא מייצגים את סכמת ה־DB בפועל.
