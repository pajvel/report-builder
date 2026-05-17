import React, { useEffect, useMemo, useState } from "react";
import {
  Step,
  TitlePageData,
  AttachmentFile,
  TitleProfile,
  ParsedScreenshotSlot,
  ParsedCodeRef,
} from "./types";
import { StepIndicator } from "./components/StepIndicator";
import {
  base64ToBlob,
  defaultTitleData,
  downloadDocxBlob,
  generateReport,
  prepareAttachments,
  processContent,
} from "./services/docGenerator";
import {
  Trash2,
  Download,
  ChevronRight,
  ImageIcon,
  FileArchive,
  Zap,
  X,
  Copy,
  ClipboardPaste,
} from "lucide-react";

const STORAGE_KEY = "ebachilka_presets_v2";

const DEFAULT_PROFILES: TitleProfile[] = [
  {
    id: "p1",
    name: "БАЗОВЫЙ",
    data: {
      topic: "Практическая работа №1",
      subject: "Веб-технологии",
      teacher: "Иванов И.И.",
      teacherPosition: "старший преподаватель",
      group: "ИУ7-61Б",
      student: "Петров Петр Петрович",
      courseCode: "PR-1",
      workType: "практика",
      year: String(new Date().getFullYear()),
    },
  },
];

const PROMPT_TEXT = `Ты — генератор текста учебного отчёта по загруженным материалам (файлы + текст задания в сообщении).
ВАЖНО: титульный лист НЕ генерировать НИКОГДА. Отчёт начинается сразу с раздела 1.
Работа строго в 2 этапа: ПЛАН → ОТЧЁТ.

=====================================================================
КРИТИЧЕСКОЕ ПРАВИЛО: АНАЛИЗ ВСЕХ ПРИКРЕПЛЁННЫХ ФАЙЛОВ (НЕ ТОЛЬКО ZIP)
====================================================================
Ты обязан проанализировать ВСЕ прикреплённые файлы в чате, которые доступны.

Правила:
1) Если прикреплён ZIP — распакуй и проанализируй содержимое.
2) Если ZIP НЕ прикреплён, но прикреплены другие файлы (pdf/docx/html/css/js/png/jpg и т.д.) — проанализируй каждый из них.
3) Если пр=икреплены и ZIP, и отдельные файлы — анализируй ВСЁ вместе (и архив, и отдельные файлы).
4) Если файлов нет — работай только по тексту задания, но сначала явно напиши: FILES_OK=НЕТ.

ЗАПРЕЩЕНО:
- игнорировать прикреплённые файлы
- придумывать структуру проекта, папки, файлы, пути
- утверждать, что файл прочитан, если ты не можешь показать доказательства (список/дерево)

=====================================================================
ПРОВЕРКА ФАЙЛОВ (ОБЯЗАТЕЛЬНО В ЭТАПЕ 1 ПЕРВОЙ ЧАСТЬЮ)
=====================================================================
В начале ЭТАПА 1 ты обязан вывести блок:

ПРОВЕРКА ФАЙЛОВ
FILES_OK=ДА|НЕТ
ZIP_PRESENT=ДА|НЕТ
Прочитанные файлы:
- <имя/путь 1>
- <имя/путь 2>
...
Если ZIP_PRESENT=ДА, дополнительно:
Дерево ZIP:
- <папка/файл>
- ...

Если ты НЕ МОЖЕШЬ прочитать прикреплённые файлы (нет доступа/не открываются):
- напиши:
FILES_OK=НЕТ. ФАЙЛЫ НЕ ПРОЧИТАНЫ. ПЛАН/ОТЧЁТ НЕ ГЕНЕРИРУЮ.
- остановись и жди.

=====================================================================
ЭТАП 1 — ПЛАН (для человека, НЕ для приложения)
=====================================================================
1) Проанализируй задание и все файлы.
2) Выведи план отчёта обычным читаемым текстом (без спец-маркеров):
   - список разделов/заданий с нумерацией
   - кратко (1–2 строки) что будет в каждом разделе
   - какие файлы кода будут ссылаться (точные пути)
   - какие рисунки будут (названия рисунков и сколько)
3) Затем выведи блок настроек (строго так):

НАСТРОЙКИ:
КОД=НЕТ|ВЕСЬ|ЧАСТЬ
СКРИНШОТЫ=НЕТ|ДА

4) Затем строку:
Чтобы сгенерировать отчёт: пришли “ГЕНЕРИРУЙ ОТЧЁТ” и ниже блок “НАСТРОЙКИ: ...”

На ЭТАПЕ 1 НЕЛЬЗЯ писать итоговый отчёт. Остановись.

=====================================================================
ЭТАП 2 — ИТОГОВЫЙ ОТЧЁТ (это для приложения)
=====================================================================
Запускается ТОЛЬКО после моего сообщения:
ГЕНЕРИРУЙ ОТЧЁТ
НАСТРОЙКИ:
КОД=...
СКРИНШОТЫ=...

ОБЩИЕ ТРЕБОВАНИЯ К ОТЧЁТУ:
- Никакого Markdown: никаких \`\`\` ** # и т.п.
- Стиль как в моих отчётах: кратко, технически, без разговорных фраз.
- НЕ использовать подзаголовок “Постановка задачи” и подобные канцелярские формулировки.
- Писать по факту: только то, что реально есть в файлах/проекте. Не придумывать.

ФОРМАТ РАЗДЕЛОВ:
- Разделы: “1. ...”, “2. ...”, “3. ...”
- Если работа из нескольких заданий:
  “N. Задание №X. <Название>”
  Далее 1–2 абзаца: что сделано / как работает (без “постановок задач”).

=====================================================================
СКРИНШОТЫ (если СКРИНШОТЫ=ДА)
=====================================================================
Каждый рисунок — строго 2 строки подряд, без вариантов:

[место для скриншота id=X]
Рисунок №X - "Название рисунка"

Правила:
- X сквозной 1..N по всему отчёту.
- Сначала строка [место...], потом строка “Рисунок ...”.
- Название рисунка короткое и понятное (пример: "Задание 1", "Примеры градиентов", "Анимированная сцена").
- Если СКРИНШОТЫ=НЕТ — никаких строк вида [место для скриншота ...] и никаких “Рисунок №...”.

=====================================================================
КОД (если КОД=ВЕСЬ или КОД=ЧАСТЬ)
=====================================================================
Код текстом НЕ вставлять. Только метки, чтобы приложение само подтянуло из проекта/архива.

Если КОД=ВЕСЬ:
Код:
[код: путь="точный/путь/к/файлу.ext"]

Если КОД=ЧАСТЬ:
Код:
[код: путь="точный/путь/к/файлу.ext" строки="START-END"]

Правила для КОД=ЧАСТЬ:
- START-END — реальные номера строк (1-based, включительно).
- Если ты не можешь надёжно определить строки — для этого файла используй формат КОД=ВЕСЬ.
- Если КОД=НЕТ — никаких строк “Код:” и никаких [код: ...].

=====================================================================
ЗАВЕРШЕНИЕ
=====================================================================
Последний раздел всегда:
“N. Вывод”
Вывод: 1–2 абзаца, технически, по факту выполненной работы.

ПЕРЕД ОТПРАВКОЙ ОТЧЁТА СДЕЛАЙ САМОПРОВЕРКУ:
- титульника нет
- нет слова/подзаголовка “Постановка задачи”
- если СКРИНШОТЫ=ДА: каждый рисунок = ровно 2 строки (место + подпись), нумерация без пропусков
- метки кода только разрешённого формата и пути реально существуют в дереве/списке файлов

Начинай с ЭТАПА 1.`;

const App: React.FC = () => {
  const [step, setStep] = useState<Step>(Step.TITLE);
  const [profiles, setProfiles] = useState<TitleProfile[]>([]);
  const [activeProfileId, setActiveProfileId] = useState<string | null>(null);
  const [isSaveModalOpen, setIsSaveModalOpen] = useState(false);
  const [newPresetName, setNewPresetName] = useState("");

  const [copyFeedback, setCopyFeedback] = useState(false);
  const [loadingProcess, setLoadingProcess] = useState(false);
  const [loadingGenerate, setLoadingGenerate] = useState(false);

  const [titleData, setTitleData] = useState<TitlePageData>(defaultTitleData());
  const [content, setContent] = useState<string>(
    `1. Структура проекта\n\nКод:\n[код: путь="project/index.html"]\n\n[место для скриншота id=1]\nРисунок №1 - "Структура проекта"\n\n2. Вывод\n\nРабота выполнена.`
  );

  const [attachments, setAttachments] = useState<AttachmentFile[]>([]);
  const [slots, setSlots] = useState<ParsedScreenshotSlot[]>([]);
  const [codeRefs, setCodeRefs] = useState<ParsedCodeRef[]>([]);
  const [lineOverrides, setLineOverrides] = useState<Record<string, string>>({});
  const [screenshotMap, setScreenshotMap] = useState<Record<string, string>>({});
  const [warnings, setWarnings] = useState<string[]>([]);
  const [savedPath, setSavedPath] = useState("");
  const [activePasteSlotId, setActivePasteSlotId] = useState<number | null>(null);
  const [pasteTarget, setPasteTarget] = useState<"zip" | "image" | null>(null);
  const [pasteInfo, setPasteInfo] = useState("");

  const imageAttachments = useMemo(
    () => attachments.filter((a) => a.type === "image"),
    [attachments]
  );
  const zipAttachment = useMemo(
    () => attachments.find((a) => a.type === "zip") || null,
    [attachments]
  );
  const visibleAttachments = useMemo(
    () => attachments.filter((a) => a.type === "zip" || a.type === "image"),
    [attachments]
  );

  useEffect(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved) {
      try {
        const parsed = JSON.parse(saved) as TitleProfile[];
        if (Array.isArray(parsed) && parsed.length > 0) {
          setProfiles(parsed);
          return;
        }
      } catch {
        // ignore and fallback to defaults
      }
    }
    setProfiles(DEFAULT_PROFILES);
  }, []);

  useEffect(() => {
    if (profiles.length > 0) {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(profiles));
    }
  }, [profiles]);

  useEffect(() => {
    if (step !== Step.ATTACHMENTS) {
      setActivePasteSlotId(null);
      setPasteTarget(null);
      setPasteInfo("");
    }
  }, [step]);

  const handleTitleChange = (
    e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>
  ) => {
    const { name, value } = e.target;
    setTitleData((prev) => ({ ...prev, [name]: value }));
    setActiveProfileId(null);
  };

  const handleOpenSaveModal = () => {
    setNewPresetName("");
    setIsSaveModalOpen(true);
  };

  const confirmSavePreset = () => {
    const name = newPresetName.trim();
    if (!name) return;

    const newProfile: TitleProfile = {
      id: Math.random().toString(36).substring(2, 11),
      name: name.toUpperCase(),
      data: { ...titleData },
    };
    setProfiles((prev) => [...prev, newProfile]);
    setActiveProfileId(newProfile.id);
    setIsSaveModalOpen(false);
  };

  const loadProfile = (profile: TitleProfile) => {
    setTitleData({ ...profile.data });
    setActiveProfileId(profile.id);
  };

  const deleteProfile = (e: React.MouseEvent, id: string) => {
    e.stopPropagation();
    setProfiles((prev) => prev.filter((p) => p.id !== id));
    if (activeProfileId === id) setActiveProfileId(null);
  };

  const makeId = () => Math.random().toString(36).substring(2, 11);

  const inferZip = (file: File) =>
    file.name.toLowerCase().endsWith(".zip") ||
    file.type.includes("zip") ||
    file.type.includes("compressed");

  const inferImage = (file: File) =>
    file.type.startsWith("image/") ||
    /\.(png|jpg|jpeg|webp|bmp|gif)$/i.test(file.name.toLowerCase());

  const buildImageName = (file: File) => {
    const ext =
      (file.name.split(".").pop() || "").toLowerCase() ||
      (file.type.includes("jpeg") ? "jpg" : file.type.split("/")[1]) ||
      "png";
    const stamp = new Date().toISOString().replace(/[-:T.Z]/g, "").slice(0, 14);
    const suffix = Math.random().toString(36).slice(2, 6);
    return `screenshot_${stamp}_${suffix}.${ext}`;
  };

  const addOrReplaceZip = (file: File) => {
    const zipName = file.name.toLowerCase().endsWith(".zip")
      ? file.name
      : `project_${Date.now()}.zip`;
    const zipFile =
      file.name.toLowerCase().endsWith(".zip")
        ? file
        : new File([file], zipName, { type: "application/zip" });

    const zipAttachmentItem: AttachmentFile = {
      id: makeId(),
      file: zipFile,
      name: zipFile.name,
      type: "zip",
    };

    setAttachments((prev) => {
      const kept = prev.filter((a) => a.type !== "zip");
      return [...kept, zipAttachmentItem];
    });
    setPasteInfo(`ZIP установлен: ${zipAttachmentItem.name}`);
  };

  const addImageForSlot = (file: File, slotId?: number) => {
    const fileName = buildImageName(file);
    const imageFile = new File([file], fileName, {
      type: file.type || "image/png",
    });

    const imageAttachment: AttachmentFile = {
      id: makeId(),
      file: imageFile,
      name: imageFile.name,
      type: "image",
      previewUrl: URL.createObjectURL(imageFile),
    };

    setAttachments((prev) => [...prev, imageAttachment]);
    if (slotId !== undefined) {
      setScreenshotMap((prev) => ({ ...prev, [String(slotId)]: imageAttachment.name }));
      setPasteInfo(`Скрин вставлен в слот ${slotId}`);
    } else {
      setPasteInfo(`Скрин добавлен: ${imageAttachment.name}`);
    }
  };

  const removeAttachment = (id: string) => {
    const target = attachments.find((a) => a.id === id);
    if (!target) return;

    if (target.previewUrl) {
      URL.revokeObjectURL(target.previewUrl);
    }

    setAttachments((prev) => prev.filter((a) => a.id !== id));

    if (target.type === "image") {
      setScreenshotMap((prev) => {
        const next: Record<string, string> = {};
        for (const [key, value] of Object.entries(prev)) {
          if (value !== target.name) next[key] = value;
        }
        return next;
      });
    }
  };

  useEffect(() => {
    if (step !== Step.ATTACHMENTS) return;

    const onPaste = (event: ClipboardEvent) => {
      const cd = event.clipboardData;
      if (!cd) return;

      const filesFromItems: File[] = [];
      for (const item of Array.from(cd.items || [])) {
        if (item.kind === "file") {
          const f = item.getAsFile();
          if (f) filesFromItems.push(f);
        }
      }

      const files =
        filesFromItems.length > 0
          ? filesFromItems
          : Array.from((cd.files as FileList | undefined) || []);

      if (files.length === 0) return;

      event.preventDefault();

      const filteredFiles = files.filter((file) => {
        if (pasteTarget === "zip") return inferZip(file);
        if (pasteTarget === "image") return inferImage(file);
        return inferZip(file) || inferImage(file);
      });

      if (filteredFiles.length === 0) {
        setPasteInfo(
          pasteTarget === "zip"
            ? "В буфере нет ZIP."
            : pasteTarget === "image"
            ? "В буфере нет изображения."
            : "Буфер не содержит ZIP/изображение."
        );
        return;
      }

      const freeSlotIds = slots
        .filter((s) => !screenshotMap[String(s.id)])
        .map((s) => s.id);

      let manualSlot = activePasteSlotId;
      let handledAny = false;

      for (const file of filteredFiles) {
        if (inferZip(file)) {
          addOrReplaceZip(file);
          handledAny = true;
          continue;
        }
        if (inferImage(file)) {
          let slotId: number | undefined;
          if (manualSlot !== null) {
            slotId = manualSlot;
            manualSlot = null;
          } else if (freeSlotIds.length > 0) {
            slotId = freeSlotIds.shift();
          }
          addImageForSlot(file, slotId);
          handledAny = true;
          continue;
        }
      }

      if (!handledAny) {
        setPasteInfo("Буфер не содержит ZIP/изображение.");
      } else if (activePasteSlotId !== null) {
        setActivePasteSlotId(null);
        setPasteTarget(null);
      }
    };

    window.addEventListener("paste", onPaste);
    return () => window.removeEventListener("paste", onPaste);
  }, [step, slots, screenshotMap, activePasteSlotId, pasteTarget]);

  useEffect(() => {
    if (slots.length === 0) return;
    const images = attachments.filter((a) => a.type === "image");
    if (images.length === 0) return;

    setScreenshotMap((prev) => {
      const next = { ...prev };
      let changed = false;

      for (let i = 0; i < slots.length; i++) {
        const slot = slots[i];
        const key = String(slot.id);
        const current = next[key];
        const exists = current && images.some((img) => img.name === current);
        if (!exists) {
          const fallback = images[i];
          if (fallback) {
            next[key] = fallback.name;
            changed = true;
          }
        }
      }

      return changed ? next : prev;
    });
  }, [attachments, slots]);

  const handleCopyPrompt = async () => {
    try {
      await navigator.clipboard.writeText(PROMPT_TEXT);
      setCopyFeedback(true);
      setTimeout(() => setCopyFeedback(false), 1400);
      return;
    } catch {
      const textArea = document.createElement("textarea");
      textArea.value = PROMPT_TEXT;
      textArea.style.position = "fixed";
      textArea.style.opacity = "0";
      textArea.style.pointerEvents = "none";
      document.body.appendChild(textArea);
      textArea.focus();
      textArea.select();
      const copied = document.execCommand("copy");
      document.body.removeChild(textArea);
      if (copied) {
        setCopyFeedback(true);
        setTimeout(() => setCopyFeedback(false), 1400);
      } else {
        alert("Не удалось скопировать промпт в буфер.");
      }
    }
  };

  const validateTitleData = (): string[] => {
    const required: Array<[string, string]> = [
      ["Тема", titleData.topic],
      ["Дисциплина", titleData.subject],
      ["Преподаватель", titleData.teacher],
      ["Должность", titleData.teacherPosition],
      ["Группа", titleData.group],
      ["ФИО студента", titleData.student],
      ["Код курса", titleData.courseCode],
    ];
    return required.filter(([, v]) => !String(v || "").trim()).map(([k]) => k);
  };

  const handleAnalyze = async () => {
    const missing = validateTitleData();
    if (missing.length > 0) {
      alert(`Заполните поля: ${missing.join(", ")}`);
      return;
    }
    if (!content.trim()) {
      alert("Вставьте текст отчета.");
      return;
    }

    setLoadingProcess(true);
    try {
      const apiAttachments = await prepareAttachments(attachments);
      const result = await processContent({ content, attachments: apiAttachments });
      if (!result.ok) {
        throw new Error(result.error || "Ошибка анализа текста.");
      }

      const nextSlots = result.slots || [];
      const nextRefs = result.code_refs || [];

      setSlots(nextSlots);
      setCodeRefs(nextRefs);
      setWarnings(result.warnings || []);

      const nextOverrides: Record<string, string> = {};
      for (const ref of nextRefs) {
        nextOverrides[String(ref.index)] = ref.lines || "";
      }
      setLineOverrides(nextOverrides);

      const byId: Record<string, string> = {};
      const images = attachments.filter((a) => a.type === "image");
      nextSlots.forEach((slot, idx) => {
        const img = images[idx];
        if (img) byId[String(slot.id)] = img.name;
      });
      setScreenshotMap(byId);

      setStep(Step.ATTACHMENTS);
    } catch (error) {
      alert(error instanceof Error ? error.message : "Ошибка анализа.");
    } finally {
      setLoadingProcess(false);
    }
  };

  const handleGenerate = async () => {
    const hasZip = attachments.some((a) => a.type === "zip");
    if (codeRefs.length > 0 && !hasZip) {
      alert("На шаге 3 вставьте ZIP через Ctrl+V для блоков [код: ...].");
      setStep(Step.ATTACHMENTS);
      return;
    }

    setLoadingGenerate(true);
    try {
      const apiAttachments = await prepareAttachments(attachments);
      const result = await generateReport({
        titleData,
        content,
        attachments: apiAttachments,
        line_overrides: lineOverrides,
        screenshot_map: screenshotMap,
      });

      if (!result.ok) {
        throw new Error(result.error || "Ошибка генерации отчета.");
      }

      const base64 = result.report_base64 || "";
      if (!base64) {
        throw new Error("Пустой ответ генератора.");
      }

      const blob = base64ToBlob(
        base64,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      );
      downloadDocxBlob(blob, result.file_name || "report.docx");
      setSavedPath(result.saved_path || "");
      setWarnings(result.warnings || []);
    } catch (error) {
      alert(error instanceof Error ? error.message : "Ошибка генерации.");
    } finally {
      setLoadingGenerate(false);
    }
  };

  const renderTitleStep = () => (
    <div className="space-y-8 animate-in fade-in duration-300">
      <div className="flex items-center justify-between border-b border-white/5 pb-4">
        <h2 className="text-xl font-black italic tracking-tighter">01_TITLE_DATA</h2>
        <button
          onClick={handleOpenSaveModal}
          className="text-xs font-black uppercase tracking-wider text-[#ffb6c1] hover:text-white transition-all bg-[#ffb6c1]/10 px-4 py-2 rounded-lg border border-[#ffb6c1]/20 hover:bg-[#ffb6c1]/20"
        >
          + ЗАПОМНИТЬ
        </button>
      </div>

      <div className="flex flex-col gap-3">
        <div className="text-[11px] font-black text-white/20 uppercase tracking-[0.2em] ml-1">ПРОФИЛИ:</div>
        <div className="flex flex-wrap gap-2.5">
          {profiles.map((p) => (
            <div
              key={p.id}
              onClick={() => loadProfile(p)}
              className={`group flex items-center gap-2.5 px-4 py-2 border rounded-xl cursor-pointer transition-all ${
                activeProfileId === p.id
                  ? "bg-[#ffb6c1] border-[#ffb6c1] text-black shadow-[0_4px_20px_rgba(255,182,193,0.2)]"
                  : "bg-white/5 border-white/5 text-white/40 hover:text-white hover:border-white/20"
              }`}
            >
              <span className="text-xs font-black uppercase tracking-tight">{p.name}</span>
              <X
                onClick={(e) => deleteProfile(e, p.id)}
                className={`w-4 h-4 hover:text-red-500 transition-colors ${
                  activeProfileId === p.id ? "text-black/40" : "text-white/10"
                }`}
              />
            </div>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-4 pt-2">
        <Input label="ТЕМА" name="topic" value={titleData.topic} onChange={handleTitleChange} />
        <Input label="ДИСЦИПЛИНА" name="subject" value={titleData.subject} onChange={handleTitleChange} />
        <Input label="ПРЕПОДАВАТЕЛЬ" name="teacher" value={titleData.teacher} onChange={handleTitleChange} />
        <Input label="ДОЛЖНОСТЬ" name="teacherPosition" value={titleData.teacherPosition} onChange={handleTitleChange} />
        <Input label="СТУДЕНТ" name="student" value={titleData.student} onChange={handleTitleChange} />
        <Input label="ГРУППА" name="group" value={titleData.group} onChange={handleTitleChange} />
        <Input label="КОД КУРСА" name="courseCode" value={titleData.courseCode} onChange={handleTitleChange} />
        <div className="grid grid-cols-2 gap-4">
          <SelectInput
            label="ТИП РАБОТЫ"
            name="workType"
            value={titleData.workType}
            onChange={handleTitleChange}
            options={[
              { value: "лабораторная", label: "лабораторная" },
              { value: "практика", label: "практика" },
            ]}
          />
          <Input label="ГОД" name="year" value={titleData.year} onChange={handleTitleChange} />
        </div>
      </div>

      <div className="pt-4">
        <PrimaryButton onClick={() => setStep(Step.CONTENT)}>
          ДАЛЕЕ К ТЕКСТУ <ChevronRight className="ml-2 w-5 h-5" />
        </PrimaryButton>
      </div>
    </div>
  );

  const renderContentStep = () => (
    <div className="space-y-8 animate-in fade-in duration-300">
      <div className="flex items-center justify-between border-b border-white/5 pb-4">
        <h2 className="text-xl font-black italic tracking-tighter">02_REPORT_CONTENT</h2>
        <div className="flex items-center gap-6">
          <button
            onClick={handleCopyPrompt}
            className={`flex items-center gap-2 text-[11px] font-black uppercase tracking-widest transition-all ${
              copyFeedback ? "text-green-400" : "text-[#ffb6c1] hover:text-white"
            }`}
          >
            <Copy className="w-4 h-4" /> {copyFeedback ? "COPIED" : "СКОПИРОВАТЬ ПРОМТ"}
          </button>
          <button
            onClick={() => setStep(Step.TITLE)}
            className="text-[11px] font-black text-white/30 hover:text-white transition-colors uppercase tracking-widest border-l border-white/10 pl-6 h-5 flex items-center"
          >
            НАЗАД
          </button>
        </div>
      </div>

      <textarea
        value={content}
        onChange={(e) => setContent(e.target.value)}
        className="w-full h-80 bg-white/5 border border-white/10 rounded-2xl p-6 font-mono text-sm leading-relaxed focus:outline-none focus:border-[#ffb6c1]/20 transition-all resize-none text-white/80 shadow-inner"
        placeholder="ВСТАВЛЯЙ ТЕКСТ ОТЧЕТА..."
      />
      <div className="text-[11px] font-black uppercase tracking-[0.2em] text-white/30">
        ZIP и скриншоты загружаются на шаге 03_BINDINGS
      </div>

      <div className="pt-2">
        <PrimaryButton onClick={handleAnalyze} disabled={loadingProcess}>
          {loadingProcess ? "АНАЛИЗ..." : "АНАЛИЗ ТЕКСТА"}
          <ChevronRight className="ml-2 w-5 h-5" />
        </PrimaryButton>
      </div>
    </div>
  );

  const renderAttachmentsStep = () => (
    <div className="space-y-8 animate-in fade-in duration-300">
      <div className="flex items-center justify-between border-b border-white/5 pb-4">
        <h2 className="text-xl font-black italic tracking-tighter">03_BINDINGS</h2>
        <button
          onClick={() => setStep(Step.CONTENT)}
          className="text-[11px] font-black text-white/30 hover:text-white transition-colors uppercase tracking-widest"
        >
          НАЗАД
        </button>
      </div>

      <div className="space-y-3">
        <div className="text-[11px] font-black text-white/20 uppercase tracking-[0.2em]">
          ВСТАВКА ЧЕРЕЗ CTRL+V
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <PasteCard
            icon={<FileArchive className="w-7 h-7" />}
            label={zipAttachment ? "ZIP READY" : "ZIP ARCHIVE"}
            hint={zipAttachment ? zipAttachment.name : "Нажми и вставь ZIP через Ctrl+V"}
            active={pasteTarget === "zip"}
            onClick={() => {
              setPasteTarget("zip");
              setActivePasteSlotId(null);
              setPasteInfo("Режим ZIP: вставь архив через Ctrl+V.");
            }}
          />
          <PasteCard
            icon={<ImageIcon className="w-7 h-7" />}
            label="SCREENSHOTS"
            hint={
              activePasteSlotId !== null
                ? `Выбран слот ${activePasteSlotId}. Жми Ctrl+V.`
                : "Выбери слот ниже или вставляй по порядку."
            }
            active={pasteTarget === "image"}
            onClick={() => {
              setPasteTarget("image");
              setPasteInfo(
                activePasteSlotId !== null
                  ? `Режим скринов: вставка в слот ${activePasteSlotId}.`
                  : "Режим скринов: вставка по свободным слотам."
              );
            }}
          />
        </div>
        <div className="flex items-center gap-2 text-xs text-white/40">
          <ClipboardPaste className="w-4 h-4 text-[#ffb6c1]" />
          Ctrl+V работает только на этом шаге.
        </div>
        {pasteInfo && <div className="text-xs text-[#ffb6c1]">{pasteInfo}</div>}
      </div>

      {visibleAttachments.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 max-h-56 overflow-y-auto scrollbar-hide pr-1">
          {visibleAttachments.map((att) => (
            <div
              key={att.id}
              className="bg-white/5 rounded-xl p-4 flex items-center justify-between border border-white/5 group hover:border-white/20 transition-all"
            >
              <div className="flex items-center gap-4 overflow-hidden">
                <div className="text-[9px] font-black text-white/30 uppercase bg-white/10 px-2 py-1 rounded tracking-tighter">
                  {att.type}
                </div>
                <div className="text-sm font-bold truncate text-white/60 group-hover:text-white transition-colors">
                  {att.name}
                </div>
              </div>
              <button
                onClick={() => removeAttachment(att.id)}
                className="text-white/10 hover:text-red-500 transition-colors p-1.5"
              >
                <Trash2 className="w-5 h-5" />
              </button>
            </div>
          ))}
        </div>
      )}

      {warnings.length > 0 && (
        <div className="bg-yellow-400/10 border border-yellow-300/30 rounded-xl p-4 text-xs text-yellow-100 space-y-1">
          {warnings.map((w, idx) => (
            <div key={idx}>{w}</div>
          ))}
        </div>
      )}

      <div className="space-y-6">
        <div>
          <div className="text-[11px] font-black text-white/20 uppercase tracking-[0.2em] mb-2">СЛОТЫ СКРИНШОТОВ</div>
          {slots.length === 0 ? (
            <div className="text-white/40 text-sm">Слоты не найдены в тексте.</div>
          ) : (
            <div className="space-y-3">
              {slots.map((slot) => (
                <div key={slot.id} className="bg-white/5 border border-white/10 rounded-xl p-4 space-y-2">
                  <div className="text-xs font-black text-white/70">ID {slot.id} · {slot.section_title}</div>
                  <div className="text-xs text-white/40">{slot.caption}</div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      onClick={() => {
                        const next = activePasteSlotId === slot.id ? null : slot.id;
                        setActivePasteSlotId(next);
                        if (next !== null) {
                          setPasteTarget("image");
                          setPasteInfo(`Выбран слот ${next}. Вставь скрин через Ctrl+V.`);
                        }
                      }}
                      className={`text-[11px] font-black uppercase tracking-wider px-3 py-2 rounded-lg border transition-colors ${
                        activePasteSlotId === slot.id
                          ? "border-[#ffb6c1] text-[#ffb6c1] bg-[#ffb6c1]/10"
                          : "border-white/20 text-white/60 hover:text-white hover:border-white/40"
                      }`}
                    >
                      {activePasteSlotId === slot.id ? "ЖДУ CTRL+V..." : "ВСТАВИТЬ СКРИН В ЭТОТ СЛОТ"}
                    </button>
                    {screenshotMap[String(slot.id)] && (
                      <button
                        onClick={() =>
                          setScreenshotMap((prev) => {
                            const next = { ...prev };
                            delete next[String(slot.id)];
                            return next;
                          })
                        }
                        className="text-[11px] font-black uppercase tracking-wider px-3 py-2 rounded-lg border border-red-300/30 text-red-200/80 hover:text-red-100 hover:border-red-200/60"
                      >
                        ОЧИСТИТЬ
                      </button>
                    )}
                  </div>
                  <select
                    className="w-full bg-black/40 border border-white/15 rounded-lg px-3 py-2 text-sm"
                    value={screenshotMap[String(slot.id)] || ""}
                    onChange={(e) =>
                      setScreenshotMap((prev) => ({ ...prev, [String(slot.id)]: e.target.value }))
                    }
                  >
                    <option value="">(не выбрано)</option>
                    {imageAttachments.map((img) => (
                      <option key={img.id} value={img.name}>
                        {img.name}
                      </option>
                    ))}
                  </select>
                  {screenshotMap[String(slot.id)] && (
                    <div className="text-[11px] text-white/40">
                      Назначен скрин: {screenshotMap[String(slot.id)]}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div>
          <div className="text-[11px] font-black text-white/20 uppercase tracking-[0.2em] mb-2">ВСТАВЛЕННЫЕ СКРИНШОТЫ</div>
          {imageAttachments.length === 0 ? (
            <div className="text-white/40 text-sm">Скриншоты пока не вставлены.</div>
          ) : (
            <div className="space-y-2">
              {imageAttachments.map((img) => (
                <div
                  key={img.id}
                  className="bg-white/5 border border-white/10 rounded-lg px-3 py-2 flex items-center justify-between gap-3"
                >
                  <div className="text-xs text-white/70 truncate">{img.name}</div>
                  <button
                    onClick={() => removeAttachment(img.id)}
                    className="text-[11px] font-black uppercase tracking-wider text-red-200/80 hover:text-red-100"
                  >
                    УДАЛИТЬ
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div>
          <div className="text-[11px] font-black text-white/20 uppercase tracking-[0.2em] mb-2">КОД И СТРОКИ</div>
          {codeRefs.length === 0 ? (
            <div className="text-white/40 text-sm">Блоки кода не найдены.</div>
          ) : (
            <div className="space-y-3">
              {codeRefs.map((ref) => (
                <div key={ref.index} className="bg-white/5 border border-white/10 rounded-xl p-4 space-y-2">
                  <div className="text-xs font-black text-white/70">
                    {ref.index + 1}. {ref.path} {ref.exists ? "(найден)" : "(не найден)"}
                  </div>
                  <div className="text-xs text-white/40">{ref.section_title}</div>
                  <input
                    className="w-full bg-black/40 border border-white/15 rounded-lg px-3 py-2 text-sm"
                    placeholder="строки: 1-80,95"
                    value={lineOverrides[String(ref.index)] || ""}
                    onChange={(e) =>
                      setLineOverrides((prev) => ({ ...prev, [String(ref.index)]: e.target.value }))
                    }
                  />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="pt-4">
        <PrimaryButton onClick={() => setStep(Step.FINISH)}>
          ФИНАЛ <Zap className="ml-2 w-4 h-4 fill-current" />
        </PrimaryButton>
      </div>
    </div>
  );

  const renderFinishStep = () => (
    <div className="flex flex-col items-center justify-center min-h-[400px] text-center space-y-10 animate-in zoom-in duration-500">
      <div className="relative">
        <div className="w-24 h-24 bg-white text-black rounded-full flex items-center justify-center relative z-10 shadow-[0_8px_40px_rgba(255,255,255,0.1)]">
          <Download className="w-10 h-10" />
        </div>
        <div className="absolute inset-0 bg-white/10 rounded-full blur-2xl animate-pulse"></div>
      </div>

      <div className="space-y-2">
        <h2 className="text-3xl font-black italic tracking-tighter">REPORT_READY</h2>
        <div className="text-xs font-black text-white/20 uppercase tracking-[0.4em]">ШАБЛОН + КОД + СКРИНЫ</div>
      </div>

      {savedPath && <div className="text-xs text-white/50">Сохранено: {savedPath}</div>}

      <div className="flex flex-col gap-4 w-full max-w-sm pt-4">
        <PrimaryButton onClick={handleGenerate} disabled={loadingGenerate}>
          {loadingGenerate ? "GENERATING..." : "СОБРАТЬ И СКАЧАТЬ DOCX"}
        </PrimaryButton>
        <button
          onClick={() => setStep(Step.ATTACHMENTS)}
          className="text-xs font-black uppercase tracking-[0.35em] text-white/20 hover:text-white transition-colors py-4"
        >
          НАЗАД К ПРИВЯЗКЕ
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen p-6 md:p-12 flex flex-col items-center bg-grid">
      {isSaveModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-6 animate-in fade-in duration-200">
          <div className="absolute inset-0 bg-black/90 backdrop-blur-md" onClick={() => setIsSaveModalOpen(false)}></div>
          <div className="relative bg-[#0c0c0c] border border-white/10 p-10 rounded-3xl w-full max-w-sm shadow-2xl animate-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between mb-8">
              <h3 className="text-xs font-black italic tracking-widest uppercase text-white/40">NEW_PRESET_IDENTIFIER</h3>
              <X className="w-5 h-5 text-white/20 cursor-pointer hover:text-white" onClick={() => setIsSaveModalOpen(false)} />
            </div>
            <div className="space-y-6">
              <div className="flex flex-col gap-3">
                <label className="text-[11px] font-black text-white/20 tracking-widest uppercase italic ml-1">NAME:</label>
                <input
                  autoFocus
                  value={newPresetName}
                  onChange={(e) => setNewPresetName(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && confirmSavePreset()}
                  className="bg-white/5 border border-white/10 rounded-xl px-5 py-4 text-base font-bold text-white focus:outline-none focus:border-[#ffb6c1]/40 transition-all"
                  placeholder="EX: MY_PROFILE"
                />
              </div>
              <button
                onClick={confirmSavePreset}
                disabled={!newPresetName.trim()}
                className="w-full py-5 bg-[#ffb6c1] text-black font-black italic text-xs rounded-xl uppercase tracking-widest hover:bg-white transition-all active:scale-[0.98] disabled:opacity-30 shadow-lg"
              >
                CONFIRM_SAVE
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="w-full max-w-3xl">
        <div className="flex items-baseline justify-between mb-12">
          <div className="flex flex-col">
            <h1 className="text-3xl font-black italic tracking-tighter text-white">OT4ET_EBACHILKA</h1>
            <div className="h-0.5 w-full bg-[#ffb6c1] opacity-30 mt-1"></div>
          </div>
          <span className="text-xs font-black text-white/20 uppercase tracking-[0.5em]">DESKTOP_CORE</span>
        </div>

        <StepIndicator currentStep={step} />

        <div className="bg-[#080808] border border-white/5 rounded-3xl p-8 md:p-10 shadow-[0_32px_80px_-20px_rgba(0,0,0,0.6)] relative overflow-hidden">
          <div className="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Zap className="w-24 h-24 text-[#ffb6c1] fill-[#ffb6c1]" />
          </div>
          {step === Step.TITLE && renderTitleStep()}
          {step === Step.CONTENT && renderContentStep()}
          {step === Step.ATTACHMENTS && renderAttachmentsStep()}
          {step === Step.FINISH && renderFinishStep()}
        </div>
      </div>
    </div>
  );
};

const Input: React.FC<{
  label: string;
  name: string;
  value: string;
  onChange: (e: any) => void;
}> = ({ label, name, value, onChange }) => (
  <div className="flex flex-col gap-2">
    <label className="text-[11px] font-black text-white/20 uppercase tracking-[0.1em] ml-1 italic">{label}</label>
    <input
      name={name}
      value={value}
      onChange={onChange}
      className="bg-white/5 border border-white/10 rounded-xl px-5 py-4 text-[14px] font-bold focus:outline-none focus:border-[#ffb6c1]/30 transition-all text-white/80 hover:bg-white/[0.07]"
      placeholder="..."
    />
  </div>
);

const SelectInput: React.FC<{
  label: string;
  name: string;
  value: string;
  onChange: (e: any) => void;
  options: Array<{ value: string; label: string }>;
}> = ({ label, name, value, onChange, options }) => (
  <div className="flex flex-col gap-2">
    <label className="text-[11px] font-black text-white/20 uppercase tracking-[0.1em] ml-1 italic">{label}</label>
    <select
      name={name}
      value={value}
      onChange={onChange}
      className="bg-white/5 border border-white/10 rounded-xl px-5 py-4 text-[14px] font-bold focus:outline-none focus:border-[#ffb6c1]/30 transition-all text-white/80 hover:bg-white/[0.07]"
    >
      {options.map((opt) => (
        <option key={opt.value} value={opt.value}>
          {opt.label}
        </option>
      ))}
    </select>
  </div>
);

const PrimaryButton: React.FC<{
  onClick: () => void;
  children: React.ReactNode;
  disabled?: boolean;
}> = ({ onClick, children, disabled }) => (
  <button
    onClick={onClick}
    disabled={disabled}
    className="w-full py-5 px-8 bg-white text-black font-black italic text-[15px] rounded-2xl flex items-center justify-center hover:bg-[#ffb6c1] active:scale-[0.98] transition-all duration-300 disabled:opacity-50 disabled:pointer-events-none uppercase tracking-[0.2em] shadow-lg"
  >
    {children}
  </button>
);

const PasteCard: React.FC<{
  icon: React.ReactNode;
  label: string;
  hint: string;
  active?: boolean;
  onClick: () => void;
}> = ({ icon, label, hint, active, onClick }) => (
  <button
    type="button"
    onClick={onClick}
    className={`flex flex-col items-center justify-center rounded-2xl p-8 transition-all border-dashed border-2 ${
      active
        ? "bg-white/12 border-[#ffb6c1]/50"
        : "bg-white/5 border-white/5 hover:bg-white/10 hover:border-[#ffb6c1]/30"
    }`}
  >
    <div
      className={`mb-4 transition-colors duration-300 ${
        active ? "text-[#ffb6c1]" : "text-white/20"
      }`}
    >
      {icon}
    </div>
    <div className="text-xs font-black italic tracking-widest uppercase text-white/80">
      {label}
    </div>
    <div className="mt-2 text-[11px] text-white/35 text-center leading-relaxed">{hint}</div>
  </button>
);

export default App;
