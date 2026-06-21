import os
import subprocess
import tempfile
import shutil
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, scrolledtext

# ---------- 配置区域（可手动修改）----------
FFMPEG_EXE = "ffmpeg.exe"        # 如果不在 PATH 中，请写完整路径，如 r"D:\tools\ffmpeg.exe"
DPGMUX_EXE = "dpgmux.exe"        # 同理
DEFAULT_OUTPUT_DIR = "DPG_Output"   # 默认输出子文件夹名称（当用户未选择时使用）
WIDTH = 256
HEIGHT = 192
FPS = 20
VIDEO_BITRATE = "384k"
AUDIO_BITRATE = "128k"
# -----------------------------------------

class DPGConverterGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("MP4 转 DPG 批量转换器 (带缓存机制)")
        self.root.geometry("700x650")

        # 文件列表
        self.file_list = []
        # [修改] 输出目录默认使用配置值，但用户可以更改
        self.output_dir = Path.cwd() / DEFAULT_OUTPUT_DIR

        # 界面控件
        self.create_widgets()

        # 转换状态
        self.is_converting = False
        self.convert_thread = None

    def create_widgets(self):
        # ===== 第一行：输出目录选择 ===== [新增]
        output_frame = ttk.Frame(self.root)
        output_frame.pack(pady=5, fill=tk.X, padx=5)

        ttk.Label(output_frame, text="输出目录:").pack(side=tk.LEFT, padx=(0,5))

        self.output_path_var = tk.StringVar(value=str(self.output_dir))
        output_entry = ttk.Entry(output_frame, textvariable=self.output_path_var, state='readonly')
        output_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0,5))

        browse_btn = ttk.Button(output_frame, text="浏览...", command=self.browse_output_dir)
        browse_btn.pack(side=tk.RIGHT)

        # ===== 第二行：文件操作按钮 =====
        top_frame = ttk.Frame(self.root)
        top_frame.pack(pady=5, fill=tk.X, padx=5)

        ttk.Button(top_frame, text="添加文件", command=self.add_files).pack(side=tk.LEFT, padx=5)
        ttk.Button(top_frame, text="清空列表", command=self.clear_files).pack(side=tk.LEFT, padx=5)
        ttk.Button(top_frame, text="移除选中", command=self.remove_selected).pack(side=tk.LEFT, padx=5)

        # ===== 文件列表 =====
        list_frame = ttk.Frame(self.root)
        list_frame.pack(pady=5, fill=tk.BOTH, expand=True, padx=5)

        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED, yscrollcommand=scrollbar.set)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=self.listbox.yview)

        # ===== 状态栏 =====
        status_frame = ttk.Frame(self.root)
        status_frame.pack(pady=5, fill=tk.X, padx=5)

        self.status_label = ttk.Label(status_frame, text="就绪")
        self.status_label.pack(side=tk.LEFT, padx=5)

        self.progress_var = tk.DoubleVar()
        self.progress_bar = ttk.Progressbar(status_frame, variable=self.progress_var, maximum=100)
        self.progress_bar.pack(side=tk.RIGHT, padx=5, fill=tk.X, expand=True)

        # ===== 日志输出框 =====
        log_frame = ttk.LabelFrame(self.root, text="转换日志")
        log_frame.pack(pady=5, fill=tk.BOTH, expand=True, padx=5)

        self.log_text = scrolledtext.ScrolledText(log_frame, height=10, state='disabled')
        self.log_text.pack(fill=tk.BOTH, expand=True)

        # ===== 底部按钮 =====
        bottom_frame = ttk.Frame(self.root)
        bottom_frame.pack(pady=10, fill=tk.X, padx=5)

        self.convert_btn = ttk.Button(bottom_frame, text="开始转换", command=self.start_conversion)
        self.convert_btn.pack(side=tk.LEFT, padx=5)

        ttk.Button(bottom_frame, text="打开输出文件夹", command=self.open_output).pack(side=tk.LEFT, padx=5)

        # 缓存映射表
        self.temp_to_final = {}

    # ===== [新增] 浏览输出目录 =====
    def browse_output_dir(self):
        dir_selected = filedialog.askdirectory(title="选择输出目录")
        if dir_selected:
            self.output_dir = Path(dir_selected)
            self.output_path_var.set(str(self.output_dir))
            self.log(f"输出目录已更改为: {self.output_dir}")

    def add_files(self):
        files = filedialog.askopenfilenames(
            title="选择视频文件",
            filetypes=[("视频文件", "*.mp4 *.avi *.mkv *.mov *.wmv"), ("所有文件", "*.*")]
        )
        for f in files:
            if f not in self.file_list:
                self.file_list.append(f)
                self.listbox.insert(tk.END, os.path.basename(f))
        self.update_status(f"已添加 {len(files)} 个文件，当前共 {len(self.file_list)} 个")

    def clear_files(self):
        self.file_list.clear()
        self.listbox.delete(0, tk.END)
        self.update_status("列表已清空")

    def remove_selected(self):
        selected = self.listbox.curselection()
        for idx in reversed(selected):
            del self.file_list[idx]
            self.listbox.delete(idx)
        self.update_status(f"已移除选中，当前共 {len(self.file_list)} 个")

    def update_status(self, msg):
        self.status_label.config(text=msg)
        self.log(msg)

    def log(self, msg, level="INFO"):
        self.log_text.config(state='normal')
        self.log_text.insert(tk.END, f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state='disabled')

    def open_output(self):
        if self.output_dir.exists():
            os.startfile(self.output_dir)
        else:
            self.log("输出目录尚未创建", "WARN")

    def start_conversion(self):
        if self.is_converting:
            self.log("转换正在进行中，请勿重复点击", "WARN")
            return
        if not self.file_list:
            self.log("文件列表为空，请添加文件", "WARN")
            return
        # 检查可执行文件
        if not shutil.which(FFMPEG_EXE) and not Path(FFMPEG_EXE).exists():
            self.log(f"找不到 ffmpeg 可执行文件: {FFMPEG_EXE}", "ERROR")
            return
        if not shutil.which(DPGMUX_EXE) and not Path(DPGMUX_EXE).exists():
            self.log(f"找不到 dpgmux 可执行文件: {DPGMUX_EXE}", "ERROR")
            return

        self.is_converting = True
        self.convert_btn.config(state='disabled')
        self.progress_var.set(0)
        self.temp_to_final.clear()
        self.log("========== 开始批量转换 ==========")

        # 启动后台线程
        self.convert_thread = threading.Thread(target=self.convert_all, daemon=True)
        self.convert_thread.start()

    def convert_all(self):
        try:
            # 创建输出目录（使用用户选择的路径）
            self.output_dir.mkdir(parents=True, exist_ok=True)

            total = len(self.file_list)
            # 为每个文件生成临时输出路径
            for idx, input_path in enumerate(self.file_list):
                base = Path(input_path).stem
                import random
                suffix = f"{int(time.time())}_{random.randint(1000,9999)}"
                temp_name = f"temp_{base}_{suffix}.dpg"
                temp_path = self.output_dir / temp_name
                self.temp_to_final[temp_path] = base

            # 逐个转换
            for idx, input_path in enumerate(self.file_list):
                temp_dpg_path = list(self.temp_to_final.keys())[idx]
                self.log(f"正在转换 [{idx+1}/{total}]: {os.path.basename(input_path)} -> {temp_dpg_path.name}")
                success = self.convert_single_file(input_path, temp_dpg_path)
                if not success:
                    self.log(f"转换失败: {os.path.basename(input_path)}，终止后续任务", "ERROR")
                    break
                progress = (idx + 1) / total * 100
                self.root.after(0, lambda p=progress: self.progress_var.set(p))
                self.log(f"完成 [{idx+1}/{total}]")

            # 全部成功后重命名
            if len(self.temp_to_final) == total:
                self.log("所有文件转换完成，正在重命名...")
                for temp_path, final_base in self.temp_to_final.items():
                    final_path = temp_path.parent / f"{final_base}.dpg"
                    counter = 1
                    while final_path.exists():
                        final_path = temp_path.parent / f"{final_base}_{counter}.dpg"
                        counter += 1
                    temp_path.rename(final_path)
                    self.log(f"重命名: {temp_path.name} -> {final_path.name}")
                self.log("========== 全部转换并重命名完成！==========")
                self.root.after(0, lambda: self.update_status("转换完成！"))
            else:
                self.log("部分文件转换失败，临时文件保留在输出目录中，请检查日志。", "WARN")

        except Exception as e:
            self.log(f"转换过程发生异常: {e}", "ERROR")
        finally:
            self.is_converting = False
            self.root.after(0, lambda: self.convert_btn.config(state='normal'))
            self.root.after(0, lambda: self.progress_var.set(0))

    def convert_single_file(self, input_path, temp_dpg_path):
        work_dir = tempfile.mkdtemp(prefix="dpg_convert_", dir=self.output_dir)
        try:
            temp_audio = Path(work_dir) / "temp_audio.mp2"
            temp_video = Path(work_dir) / "temp_video.m1v"
            dpg_output = Path(work_dir) / "temp_video.dpg"

            # 音频
            cmd_audio = [
                FFMPEG_EXE, "-i", input_path, "-vn",
                "-acodec", "mp2", "-ar", "32000", "-ab", AUDIO_BITRATE,
                "-y", str(temp_audio)
            ]
            self.log(f"  转音频: {' '.join(cmd_audio)}")
            result = subprocess.run(cmd_audio, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if result.returncode != 0:
                self.log(f"  音频转码失败: {result.stderr}", "ERROR")
                return False

            # 视频
            vf_filter = (
                f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
                f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,"
                f"fps={FPS}"
            )
            cmd_video = [
                FFMPEG_EXE, "-i", input_path, "-an",
                "-c:v", "mpeg1video",
                "-vf", vf_filter,
                "-b:v", VIDEO_BITRATE,
                "-bf", "0", "-g", "12",
                "-y", str(temp_video)
            ]
            self.log(f"  转视频: {' '.join(cmd_video)}")
            result = subprocess.run(cmd_video, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if result.returncode != 0:
                self.log(f"  视频转码失败: {result.stderr}", "ERROR")
                return False

            # 封装
            cmd_dpgmux = [DPGMUX_EXE, str(temp_video.name), str(temp_audio.name)]
            self.log(f"  封装: {' '.join(cmd_dpgmux)}")
            result = subprocess.run(cmd_dpgmux, cwd=work_dir, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if result.returncode != 0:
                self.log(f"  dpgmux 封装失败: {result.stderr}", "ERROR")
                return False

            if not dpg_output.exists():
                self.log("  dpgmux 未生成 temp_video.dpg", "ERROR")
                return False

            shutil.move(str(dpg_output), str(temp_dpg_path))
            self.log(f"  临时文件已保存: {temp_dpg_path.name}")
            return True

        except Exception as e:
            self.log(f"  转换异常: {e}", "ERROR")
            return False
        finally:
            try:
                shutil.rmtree(work_dir)
            except:
                pass

if __name__ == "__main__":
    root = tk.Tk()
    app = DPGConverterGUI(root)
    root.mainloop()