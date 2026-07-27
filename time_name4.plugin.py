__id__ = "time_name"
__name__ = "Время в имени"
__description__ = "Автоматическое обновление времени в нике каждую минуту (без лагов)"
__version__ = "3.6.6"
__author__ = "@yuSK1Z (Optimized)"
__icon__ = "exteraPlugins/1"
__min_version__ = "11.12.0"

from datetime import datetime
import random
from base_plugin import BasePlugin
from android_utils import run_on_ui_thread
from client_utils import get_last_fragment, run_on_queue
from hook_utils import find_class
from java import dynamic_proxy
from ui.bulletin import BulletinHelper

class ProTimePlugin(BasePlugin):
    def __init__(self):
        super().__init__()
        self.is_active = False
        self.handler = None
        self.runnable = None
        self.base_first_name = ""
        self.last_applied_time = ""
        self.is_updating = False

    def on_plugin_load(self):
        run_on_ui_thread(lambda: BulletinHelper.show_success("Pro Time запущен (ультра-легкий режим)!", get_last_fragment()))
        self.start_engine()

    def on_plugin_unload(self):
        self.stop_engine()

    def start_engine(self):
        if self.is_active:
            return
        self.is_active = True

        try:
            from android.os import Handler, Looper
            self.handler = Handler(Looper.getMainLooper())

            RunnableClass = find_class("java.lang.Runnable")

            class TimerRunnable(dynamic_proxy(RunnableClass)):
                def __init__(self, plugin_instance):
                    super().__init__()
                    self.plugin = plugin_instance

                def run(self):
                    if not self.plugin.is_active:
                        return
                    try:
                        self.plugin.execute_name_update()
                    except Exception:
                        pass
                    
                    if self.plugin.is_active and self.plugin.handler:
                        now = datetime.now()
                        seconds_left = 60 - now.second
                        milliseconds_left = (seconds_left * 1000) - (now.microsecond // 1000)
                        random_offset = random.randint(-5000, 5000)
                        delay = max(1000, milliseconds_left + random_offset)
                        self.plugin.handler.postDelayed(self, delay)

            self.runnable = TimerRunnable(self)
            self.handler.postDelayed(self.runnable, 1000)
        except Exception:
            pass

    def stop_engine(self):
        self.is_active = False
        if self.handler and self.runnable:
            try:
                self.handler.removeCallbacks(self.runnable)
            except Exception:
                pass
        self.handler = None
        self.runnable = None
        self.is_updating = False

    def execute_name_update(self):
        if self.is_updating:
            return
        run_on_queue(self._perform_update_task)

    def _perform_update_task(self):
        try:
            current_time = datetime.now().strftime("%H:%M")

            if current_time == self.last_applied_time:
                return

            UserConfig = find_class("org.telegram.messenger.UserConfig")
            ConnectionsManager = find_class("org.telegram.tgnet.ConnectionsManager")

            account = UserConfig.selectedAccount
            conn_mgr = ConnectionsManager.getInstance(account)
            
            if not conn_mgr:
                return

            UpdateProfileReq = None
            for path in [
                "org.telegram.tgnet.tl.TL_account$updateProfile",
                "org.telegram.tgnet.TLRPC$TL_account_updateProfile"
            ]:
                try:
                    cls = find_class(path)
                    if cls is not None:
                        UpdateProfileReq = cls
                        break
                except Exception:
                    pass

            if UpdateProfileReq is None:
                return

            user_config = UserConfig.getInstance(account)
            current_user = user_config.getCurrentUser()

            if not current_user:
                return

            raw_name = str(current_user.first_name or "")

            if not self.base_first_name:
                cleaned = raw_name
                for sep in [" | ", " ["]:
                    if sep in cleaned:
                        parts = cleaned.split(sep)
                        if ":" in parts[-1]:
                            cleaned = sep.join(parts[:-1])
                        else:
                            cleaned = parts[0]
                        break
                self.base_first_name = cleaned if cleaned else "User"

            target_name = f"{self.base_first_name} | {current_time}"
            
            if raw_name == target_name:
                self.last_applied_time = current_time
                return

            self.is_updating = True
            self.last_applied_time = current_time

            req = UpdateProfileReq()
            req.flags = 1
            req.first_name = target_name
            req.last_name = current_user.last_name if current_user.last_name else ""
            req.about = current_user.about if hasattr(current_user, 'about') else ""

            # Пустой делегат без тяжелых обновлений интерфейса и базы
            class LightweightRPCListener(dynamic_proxy(find_class("org.telegram.tgnet.RequestDelegate"))):
                def __init__(self, plugin_ref):
                    super().__init__()
                    self.plugin = plugin_ref

                def run(self, response, error):
                    self.plugin.is_updating = False

            conn_mgr.sendRequest(req, LightweightRPCListener(self))

        except Exception:
            self.is_updating = False
