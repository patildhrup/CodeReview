import { useEffect, useRef } from 'react'
import Editor from '@monaco-editor/react'

export function MonacoEditor({ 
  code, 
  language = 'typescript', 
  readOnly = false, 
  theme = 'vs-dark',
  height = '400px',
  width = '100%',
  onChange 
}) {
  const editorRef = useRef(null)

  const handleEditorDidMount = (editor) => {
    editorRef.current = editor
    // Set up any custom configurations
    editor.updateOptions({
      minimap: { enabled: false },
      lineNumbers: 'on',
      fontSize: 13,
      tabSize: 2,
      wordWrap: 'on',
      scrollBeyondLastLine: false,
    })
  }

  return (
    <Editor
      height={height}
      width={width}
      defaultLanguage={language}
      defaultValue={code}
      theme={theme}
      readOnly={readOnly}
      onMount={handleEditorDidMount}
      onChange={onChange}
      options={{
        minimap: { enabled: false },
        lineNumbers: 'on',
        fontSize: 13,
        tabSize: 2,
        wordWrap: 'on',
        scrollBeyondLastLine: false,
        automaticLayout: true,
      }}
    />
  )
}