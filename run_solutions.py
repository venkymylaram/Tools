import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import os
import json
import subprocess
import sys

class DotNetSolutionManager(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(".NET Solution Manager")
        self.geometry("900x650")
        self.resizable(True, True)
        
        self.solutions_ui = []
        self._setup_ui()

    def _setup_ui(self):
        # --- Configuration Panel ---
        cfg_frame = ttk.LabelFrame(self, text="Configuration")
        cfg_frame.pack(fill="x", padx=10, pady=5)

        ttk.Label(cfg_frame, text="Root Folder:").grid(row=0, column=0, sticky="w", padx=5, pady=5)
        self.folder_var = tk.StringVar()
        ttk.Entry(cfg_frame, textvariable=self.folder_var, width=60).grid(row=0, column=1, padx=5, pady=5)
        ttk.Button(cfg_frame, text="Browse", command=self._browse_folder).grid(row=0, column=2, padx=5, pady=5)

        self.chk_rebuild = tk.BooleanVar()
        self.chk_run = tk.BooleanVar(value=True)
        ttk.Checkbutton(cfg_frame, text="Rebuild", variable=self.chk_rebuild).grid(row=1, column=0, padx=5, pady=5, sticky="w")
        ttk.Checkbutton(cfg_frame, text="Run", variable=self.chk_run).grid(row=1, column=1, padx=5, pady=5, sticky="w")

        ttk.Label(cfg_frame, text="New Connection String:").grid(row=2, column=0, sticky="nw", padx=5, pady=5)
        self.txt_conn = tk.Text(cfg_frame, height=3, width=65, wrap="word", font=("Consolas", 9))
        self.txt_conn.grid(row=2, column=1, columnspan=2, padx=5, pady=5)

        ttk.Button(cfg_frame, text="Scan & Load Solutions", command=self._load_solutions).grid(row=3, column=0, columnspan=3, pady=8)

        # --- Solutions List (Scrollable) ---
        list_frame = ttk.LabelFrame(self, text="Solutions")
        list_frame.pack(fill="both", expand=True, padx=10, pady=5)

        self.canvas = tk.Canvas(list_frame, highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.canvas.yview)
        self.scroll_frame = ttk.Frame(self.canvas)
        
        self.scroll_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-1*(e.delta/120)), "units"))

        # Header
        self._create_header()

        # --- Execute & Log ---
        exec_frame = ttk.Frame(self)
        exec_frame.pack(fill="x", padx=10, pady=5)

        self.btn_submit = ttk.Button(exec_frame, text="Submit / Execute", command=self._execute_tasks)
        self.btn_submit.pack(side="left", padx=5)

        self.log_box = scrolledtext.ScrolledText(exec_frame, height=10, state="disabled", wrap="word", font=("Consolas", 9))
        self.log_box.pack(fill="both", expand=True, padx=5, pady=5)

    def _create_header(self):
        hdr = ttk.Frame(self.scroll_frame)
        ttk.Label(hdr, text="Run?", width=6).pack(side="left", padx=5)
        ttk.Label(hdr, text="Solution Path", width=70).pack(side="left", padx=5)
        ttk.Label(hdr, text="Mode", width=25).pack(side="left", padx=5)
        hdr.pack(fill="x", pady=2)

    def _log(self, msg):
        self.log_box.config(state="normal")
        self.log_box.insert(tk.END, msg + "\n")
        self.log_box.see(tk.END)
        self.log_box.config(state="disabled")
        self.update_idletasks()

    def _browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.folder_var.set(folder)

    def _load_solutions(self):
        folder = self.folder_var.get()
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("Error", "Please select a valid folder.")
            return

        # Clear previous
        for w in self.scroll_frame.winfo_children():
            w.destroy()
        self.solutions_ui.clear()
        self._create_header()

        # ✅ FIX: Recursively search for .sln files in all subdirectories
        sln_files = []
        for root, _, files in os.walk(folder):
            for f in files:
                if f.endswith('.sln'):
                    full_path = os.path.join(root, f)
                    sln_files.append({
                        'name': f,
                        'path': full_path,
                        'display': os.path.relpath(full_path, folder).replace('\\', '/')
                    })

        if not sln_files:
            self._log("⚠️ No .sln files found in the selected folder or its subdirectories.")
            return

        self._log(f"✅ Found {len(sln_files)} solution(s). Loading UI...")
        for sln in sln_files:
            row = ttk.Frame(self.scroll_frame)
            row.pack(fill="x", pady=2)

            chk = tk.BooleanVar(value=False)
            ttk.Checkbutton(row, variable=chk).pack(side="left", padx=5)

            ttk.Label(row, text=sln['display'], anchor="w", width=75).pack(side="left", padx=5)

            mode = tk.StringVar(value="bg")
            ttk.Radiobutton(row, text="BG Run", variable=mode, value="bg").pack(side="left", padx=2)
            ttk.Radiobutton(row, text="VS Run", variable=mode, value="vs").pack(side="left", padx=2)

            self.solutions_ui.append({
                'chk': chk, 'mode': mode, 'name': sln['name'], 'path': sln['path']
            })

    def _replace_connections(self):
        folder = self.folder_var.get()
        new_conn = self.txt_conn.get("1.0", tk.END).strip()
        if not new_conn:
            return False

        self._log("🔍 Scanning for *ServiceHost/appsettings.json...")
        count = 0
        for root, dirs, _ in os.walk(folder):
            for d in dirs:
                if d.endswith("ServiceHost"):
                    cfg_path = os.path.join(root, d, "appsettings.json")
                    if os.path.exists(cfg_path):
                        if self._update_appsettings(cfg_path, new_conn):
                            count += 1
                            self._log(f"  ✔ Updated: {cfg_path}")
        self._log(f"✅ Connection string replacement complete. Updated {count} file(s).")
        return True

    def _update_appsettings(self, path, new_val):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)

            replaced = False
            if "ConnectionStrings" in data and isinstance(data["ConnectionStrings"], dict):
                for k in data["ConnectionStrings"]:
                    data["ConnectionStrings"][k] = new_val
                    replaced = True
            
            if replaced:
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2)
                return True
            return False
        except json.JSONDecodeError:
            self._log(f"⚠️ Warning: {path} contains comments or invalid JSON. Skipping.")
            return False
        except Exception as e:
            self._log(f"❌ Error updating {path}: {e}")
            return False

    def _execute_tasks(self):
        if not self.solutions_ui:
            messagebox.showwarning("Warning", "No solutions loaded. Click 'Scan & Load Solutions' first.")
            return

        if self.txt_conn.get("1.0", tk.END).strip():
            self._replace_connections()

        rebuild = self.chk_rebuild.get()
        run = self.chk_run.get()
        self._log("\n🚀 Starting execution...")

        for item in self.solutions_ui:
            if not item['chk'].get():
                continue

            sln_path = item['path']
            sln_dir = os.path.dirname(sln_path)
            mode = item['mode'].get()
            self._log(f"📦 Processing: {item['name']} [{mode.upper()}]")

            if rebuild:
                self._log("  🛠 Running dotnet build...")
                self._run_cmd(["dotnet", "build", sln_path], cwd=sln_dir)

            if run:
                if mode == "bg":
                    self._log("  ⚡ Starting background process...")
                    self._run_detached(["dotnet", "run"], cwd=sln_dir)
                elif mode == "vs":
                    self._log("  🖥️ Opening in Visual Studio...")
                    try:
                        if sys.platform == "win32":
                            os.startfile(sln_path)
                        elif sys.platform == "darwin":
                            subprocess.Popen(["open", sln_path])
                        else:
                            subprocess.Popen(["xdg-open", sln_path])
                    except Exception as e:
                        self._log(f"  ❌ Failed to open: {e}")

        self._log("✅ All selected tasks submitted.\n")

    def _run_cmd(self, cmd, cwd=None):
        try:
            result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=True)
            self._log("  ✔ Build successful.")
        except subprocess.CalledProcessError as e:
            self._log(f"  ❌ Build failed: {e.stderr.strip()}")
        except FileNotFoundError:
            self._log("  ❌ 'dotnet' command not found. Ensure .NET SDK is installed and in PATH.")

    def _run_detached(self, cmd, cwd=None):
        flags = 0
        if sys.platform == "win32":
            flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS
        try:
            subprocess.Popen(cmd, cwd=cwd, creationflags=flags, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self._log("  ✔ Background process started.")
        except Exception as e:
            self._log(f"  ❌ Failed to run: {e}")

if __name__ == "__main__":
    app = DotNetSolutionManager()
    app.mainloop()