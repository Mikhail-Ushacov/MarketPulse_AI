import { html } from "@codemirror/lang-html";
import { yaml } from "@codemirror/lang-yaml";
import { EditorView } from "@codemirror/view";
import CodeMirror from "@uiw/react-codemirror";
import { resolveTheme, useThemeStore } from "@/lib/theme";

interface Props {
  value: string;
  onChange?: (value: string) => void;
  language: "yaml" | "html";
  height?: string;
  readOnly?: boolean;
  label: string;
}

/** CodeMirror wrapper. Loaded lazily; it is the heaviest dependency of the console. */
export default function CodeEditor({ value, onChange, language, height = "320px", readOnly, label }: Props) {
  const choice = useThemeStore((s) => s.choice);
  return (
    <div className="overflow-hidden rounded-md border border-line text-xs" aria-label={label}>
      <CodeMirror
        value={value}
        height={height}
        theme={resolveTheme(choice)}
        readOnly={readOnly}
        extensions={[language === "yaml" ? yaml() : html(), EditorView.lineWrapping]}
        onChange={onChange}
        basicSetup={{ foldGutter: false, highlightActiveLine: !readOnly }}
      />
    </div>
  );
}
