from textio.textsource.textsourcebase import basetext
from myutils.wrapper import threader
import NativeUtils, windows, uuid, os, gobject, time
from difflib import SequenceMatcher
from LunaSubProcess import LunaSubProcess
from myutils.config import globalconfig, _TR


class atendrestorwindow(NativeUtils.AutoKillProcess):
    def __del__(self):
        if not self.b:
            NativeUtils.ShowLiveCaptionsWindow(self.pid, True)

    def __init__(self, pidorexe, kill: bool):
        super().__init__(pidorexe, kill=kill, hide=False)
        self.b = True

    def show(self, b):
        self.b = b
        NativeUtils.ShowLiveCaptionsWindow(self.pid, b)


def alignend(text: str, cut: str):
    # 把 cut（清空时已经显示过的文字）对齐到 text 上，返回 cut 的结尾在 text 中的位置。
    # 识别结果会被不断修正（补标点、改字、开头被截掉），所以用逐字模糊对齐，而不是精确查找。
    # 对不上（已经不是同一段了）时返回 None。
    if text.startswith(cut):
        return len(cut)
    blocks = SequenceMatcher(None, cut, text, autojunk=False).get_matching_blocks()
    a_end = b_end = matched = 0
    for a, b, size in blocks:
        if not size:
            break
        if matched == 0 and size < 2:
            # 开头碰巧相同的单个字不算对上
            continue
        # 开头可以被截掉（a 较大），但 text 本身必须从头就对得上；
        # 之后在 text 里跳得比 cut 远很多，说明是新内容里碰巧出现了相同的文字
        if b - b_end > (3 if matched == 0 else a - a_end + 3):
            break
        a_end, b_end = a + size, b + size
        matched += size
    if matched < max(2, len(cut) / 2):
        return None
    return b_end


class ClearCutter:
    # 文本区被清空后，过滤掉识别结果中清空时已经显示过的部分，只留下之后新增的内容
    giveup = 1.5

    def __init__(self):
        self.reset()
        self.pending = False

    def reset(self):
        self.cut = None
        self.failsince = None

    def request(self, current=None):
        if current is None:
            self.pending = True
        else:
            self.reset()
            self.cut = current

    def filter(self, text: str, prevline: str = None):
        # 返回要显示的文字；返回 None 表示这一次先不更新显示
        if self.pending:
            self.pending = False
            self.reset()
            self.cut = text
        if self.cut is None:
            return text
        end = alignend(text, self.cut)
        if end is not None:
            self.failsince = None
            self.cut = text[:end]
            return text[end:].lstrip(" 　、。，．,.!?！？")
        if prevline is not None and alignend(prevline, self.cut) is not None:
            # 清空时那一段已经不是最后一行了，现在这一行全是新内容
            self.reset()
            return text
        # 偶尔一次对不上可能只是识别结果在改写，等一会儿再放弃
        now = time.time()
        if self.failsince is None:
            self.failsince = now
        if now - self.failsince > self.giveup:
            self.reset()
            return text
        return None


class LiveCaptions:

    @threader
    def __dointernal(self, pid):
        last = ""
        lasttt = ""
        lastt = 0
        first = True
        uid = self.ref.uuid
        while (uid == self.ref.uuid) and (not self.ref.ending):
            if not self.ref.isautorunning:
                time.sleep(0.1)
                continue
            interval = globalconfig["sourcestatus2"]["mssr"]["refreshinterval2"]
            this = NativeUtils.GetLiveCaptionsText(pid)
            if first and this is not None:
                first = False
                self.engine.show(
                    not globalconfig["sourcestatus2"]["mssr"]["hidewindow"]
                )
            if not this:
                time.sleep(0.1)
                continue
            lines = this.splitlines()

            this = self.cutter.filter(
                lines[-1], lines[-2] if len(lines) > 1 else None
            )
            if not this:
                time.sleep(0.1)
                continue
            thist = time.time()
            need = this != last
            if thist - lastt > interval:
                if lasttt != this:
                    self.ref.dispatchtext(this, updateTranslate=True)
                lastt = thist
                lasttt = this
            if need:
                self.ref.updaterawtext(this)
            last = this

            time.sleep(0.1)

    def __init__(self, ref: "mssr"):
        self.ref = ref
        self.curr = ""
        self.cutter = ClearCutter()
        pid = self.findlcpid()
        pidorexe = pid if pid else self.lcexe
        self.engine = atendrestorwindow(
            pidorexe, kill=globalconfig["sourcestatus2"]["mssr"]["autokill"]
        )

        self.__dointernal(self.engine.pid)

    lcexe = r"C:\Windows\{}\LiveCaptions.exe".format(
        ("Sysnative", "System32")[gobject.runtime_bit_64]
    )

    def findlcpid(self):
        pids = NativeUtils.ListProcess(self.lcexe)
        return pids[0] if pids else None

    def onclear(self):
        self.cutter.request()


class MSSR:
    @staticmethod
    def getlocaleandlv(path):
        with open(os.path.join(path, "sr.ini"), "r", encoding="utf8") as ff:
            lines = ff.read()
        lines = lines.splitlines()
        kv = {}
        for l in lines:
            ls = l.split("=")
            if len(ls) != 2:
                continue
            kv[ls[0]] = ls[1]
        locale_id = kv["locale-id"]
        locale = NativeUtils.LCIDToLocaleNameEx(int(locale_id))
        lv = kv.get("license-version", "0")
        return locale, lv

    @staticmethod
    def findallmodel(checkX=False, check=None):
        from myutils.speech_packages import discover_models

        vis, paths = [], []
        for path in discover_models(check=check):
            try:
                locale, _ = MSSR.getlocaleandlv(path)
            except (OSError, ValueError, KeyError):
                continue
            if checkX:
                return path
            vis.append(locale)
            paths.append(path)
        return None if checkX else (vis, paths)

    def finddlldirectory(self):
        from myutils.speech_packages import find_runtime

        return find_runtime(self.cogdll)

    cogdll = "Microsoft.CognitiveServices.Speech.extension.embedded.sr.dll"

    def __init__(self, ref: "mssr"):
        self.ref = ref
        self.generation = ref.uuid
        self.hwnd = ref.hwnd
        self.target_pid = ref.target_pid
        self.curr = ""
        self.raw = ""
        self.cutter = ClearCutter()

        path = globalconfig["sourcestatus2"]["mssr"]["path"]
        path = self.findallmodel(checkX=True, check=path)
        path: str = os.path.abspath(path) if path else None
        if not path:
            raise Exception("无可用语言")
        if not path.isascii():
            raise Exception("请勿使用非英文路径")

        dll = self.finddlldirectory()
        if not dll:
            raise Exception("找不到运行时")
        print(path, dll, NativeUtils.QueryVersion(os.path.join(dll, self.cogdll)))
        self.engine = LunaSubProcess.mssr(
            path,
            self.getsource(),
            dll,
            self.extralicense if (self.getlocaleandlv(path)[1] != "0") else "",
        )
        self.target_ready = False
        self.hwndChanged(self.hwnd, self.target_pid)
        self.listen()
        if self.ref.uuid == self.generation and not self.ref.ending:
            self.runornot(globalconfig.get("autorun", True))

    def runornot(self, run):
        process_mode = globalconfig["sourcestatus2"]["mssr"].get("processloopback", True)
        self.engine.runornot(bool(run) and (not process_mode or self.target_ready))

    def onclear(self):
        # 用清空这一刻识别器给出的完整原文作切口，而不是等下一次结果
        self.cutter.request(self.raw)

    def gethwndppid(self, hwnd):
        pid = windows.GetWindowThreadProcessId(hwnd)
        if not pid:
            return 0
        pexe = NativeUtils.GetProcessFileName(pid)
        ppid = pid
        while True:
            _ = NativeUtils.GetParentProcessID(ppid)
            if _ in (0, ppid):
                break
            if NativeUtils.GetProcessFileName(_) != pexe:
                break
            ppid = _
        return ppid

    def hwndChanged(self, hwnd, pid=None):
        process_mode = globalconfig["sourcestatus2"]["mssr"].get("processloopback", True)
        pid = int(pid if pid is not None else self.gethwndppid(hwnd)) if process_mode else 0
        self.target_ready = bool(pid and NativeUtils.IsProcessRunning(pid))
        if process_mode and not self.target_ready:
            self.engine.runornot(False)
            return
        self.engine.write_pid(pid)


    @property
    def extralicense(self):
        return globalconfig.get("MicrosoftWindows.Speech.License", "")

    def getsource(self):
        if globalconfig["sourcestatus2"]["mssr"].get("processloopback", True):
            return "loopback"
        sources = ["loopback", "i", "o"]
        ins = []
        outs = []
        for _, _id in NativeUtils.ListEndpoints(True):
            sources.append(_id)
            ins.append(_id)
            print(_, _id)
        for _, _id in NativeUtils.ListEndpoints(False):
            sources.append(_id)
            outs.append(_id)
            print(_, _id)
        source = globalconfig["sourcestatus2"]["mssr"]["source"]
        if source and (source[1:] in sources) and (sources[0] in ("i", "o")):
            return source
        if source not in sources:
            source = sources[0]
        if source in outs:
            source = "o" + source
        elif source in ins:
            source = "i" + source
        return source

    @threader
    def listen(self):
        last = ""
        lastt = 0
        uid = self.generation
        while (uid == self.ref.uuid) and (not self.ref.ending):
            try:
                rec = self.engine.read_record()
            except BrokenPipeError:
                break  # mssr 子进程已退出 / 管道断开，退出监听
            if uid != self.ref.uuid or self.ref.ending:
                break
            kind = rec[0]
            if kind == "error":
                text = rec[1]
                if text.startswith("??"):
                    err = text[2:]
                    text = _TR("系统不支持环回录制")
                    if err:
                        hr = int(err)
                        text += ": {} {}".format(hex(hr)[2:], NativeUtils.WinErrorMessage(hr))
                gobject.base.displayinfomessage(text, "<msg_error_Origin>")
                raise Exception(text)
            elif kind == "result":
                _, ok, offset, duration, text = rec
                self.raw = "" if ok else text
                shown = self.cutter.filter(text)
                if ok:
                    # 一句识别完成，下一句和清空无关
                    self.cutter.reset()
                    if shown is None:
                        shown = text
                if not shown:
                    continue
                text = shown
                self.curr = text
                increased = text[len(last) :] if text.startswith(last) else ""
                last = text
                thist = time.time()
                if ok:
                    self.ref.dispatchtext(text, updateTranslate=True, statusok=ok)
                    lastt = thist
                self.ref.updaterawtext(text)
            elif kind == "status":
                t = rec[1]
                if t == 4:
                    gobject.base.displayinfomessage(
                        _TR("正在加载语音识别模型"), "<msg_info_refresh>"
                    )
                elif t == 1:
                    gobject.base.displayinfomessage(
                        _TR("加载完毕"), "<msg_info_refresh>"
                    )
                # t == 2 / 3：继续 / 暂停，忽略


class mssr(basetext):
    def end(self):
        old = getattr(self, "engine", None)
        self.engine = None
        self.uuid = uuid.uuid4()
        if isinstance(old, MSSR):
            old.runornot(False)
            close = getattr(old.engine, "close", None)
            if close:
                close()

    def init(self):
        self.end()
        self.hwnd = getattr(self, "hwnd", None) or gobject.base.hwnd
        self.target_pid = getattr(self, "target_pid", gobject.base.mssr_target_pid)
        process_mode = globalconfig["sourcestatus2"]["mssr"].get("processloopback", True)
        if process_mode and not (self.target_pid and NativeUtils.IsProcessRunning(self.target_pid)):
            self.target_pid = 0
            return  # Do not create a native/global capture session without a target.
        if (
            not process_mode
            and os.path.exists(LiveCaptions.lcexe)
            and globalconfig["sourcestatus2"]["mssr"]["mode"] == "indirect"
        ):
            self.engine = LiveCaptions(self)
        else:
            self._initialize_direct(self.uuid)

    @threader
    def _initialize_direct(self, generation):
        try:
            if self.uuid != generation or self.ending:
                return
            engine = MSSR(self)
            if self.uuid != generation or self.ending:
                engine.runornot(False)
                close = getattr(engine.engine, "close", None)
                if close:
                    close()
                return
            self.engine = engine
        except Exception as e:
            if self.uuid == generation and not self.ending:
                gobject.base.displayinfomessage(_TR(str(e)), "<msg_error_Origin>")

    def set_target_pid(self, pid, hwnd=None):
        pid = int(pid or 0)
        self.hwnd = hwnd
        self.target_pid = pid if pid > 0 and NativeUtils.IsProcessRunning(pid) else 0
        if not self.target_pid:
            self.end()
            return False
        # A fresh stream/recognizer avoids stopped capture state and old audio.
        self.init()
        return True

    def set_processloopback(self, enabled):
        globalconfig["sourcestatus2"]["mssr"]["processloopback"] = bool(enabled)
        if enabled:
            globalconfig["sourcestatus2"]["mssr"]["mode"] = "direct"
        self.init()

    def hwndChanged(self, hwnd):
        self.hwnd = hwnd
        if globalconfig["sourcestatus2"]["mssr"].get("processloopback", True):
            pid = windows.GetWindowThreadProcessId(hwnd) if hwnd else 0
            self.set_target_pid(pid, hwnd)
        elif isinstance(self.engine, MSSR):
            self.engine.hwndChanged(hwnd)

    def runornot(self, run):
        if not run and isinstance(self.engine, MSSR):
            self.end()
        elif run and self.engine is None:
            self.init()

    def onclear(self):
        if self.engine:
            self.engine.onclear()

    def gettextonce(self):
        if not self.engine:
            return ""
        return self.engine.curr
