import { useMemo, useRef, useState } from 'react'
import './App.css'

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

const initialMessages = [
  {
    id: crypto.randomUUID(),
    role: 'assistant',
    content: 'Upload one or more PDFs, then ask a question about their contents.',
  },
]

const formatBytes = (bytes) => {
  if (!bytes) return '0 B'

  const units = ['B', 'KB', 'MB', 'GB']
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1)
  const value = bytes / 1024 ** exponent

  return `${value.toFixed(value >= 10 || exponent === 0 ? 0 : 1)} ${units[exponent]}`
}

const getFileKey = (file) => `${file.name}-${file.size}-${file.lastModified}`

const SendIcon = () => (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="m4 11.5 15-7-4.6 15-3.1-6.1L4 11.5Z" />
    <path d="m11.3 13.4 7.7-8.9" />
  </svg>
)

const UploadIcon = () => (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="M12 15V4" />
    <path d="m7.5 8.5 4.5-4.5 4.5 4.5" />
    <path d="M5 15v3.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V15" />
  </svg>
)

const FileIcon = () => (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="M7 3.5h6.5L18 8v12.5H7V3.5Z" />
    <path d="M13.5 3.5V8H18" />
    <path d="M9.5 13h5" />
    <path d="M9.5 16h5" />
  </svg>
)

const TrashIcon = () => (
  <svg viewBox="0 0 24 24" aria-hidden="true">
    <path d="M5 7h14" />
    <path d="M9 7V5h6v2" />
    <path d="M8 10v9" />
    <path d="M12 10v9" />
    <path d="M16 10v9" />
    <path d="m7 7 1 14h8l1-14" />
  </svg>
)

function App() {
  const fileInputRef = useRef(null)
  const chatEndRef = useRef(null)
  const [files, setFiles] = useState([])
  const [messages, setMessages] = useState(initialMessages)
  const [question, setQuestion] = useState('')
  const [isDragging, setIsDragging] = useState(false)
  const [isUploading, setIsUploading] = useState(false)
  const [isAnswering, setIsAnswering] = useState(false)
  const [uploadState, setUploadState] = useState(null)
  const [error, setError] = useState('')

  const totalSize = useMemo(
    () => files.reduce((total, file) => total + file.size, 0),
    [files],
  )

  const canAsk = Boolean(question.trim()) && files.length > 0 && !isUploading && !isAnswering

  const addFiles = (incomingFiles) => {
    const pdfFiles = Array.from(incomingFiles).filter(
      (file) => file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf'),
    )

    if (!pdfFiles.length) {
      setError('Please choose PDF files only.')
      return
    }

    setFiles((currentFiles) => {
      const existingKeys = new Set(currentFiles.map(getFileKey))
      const nextFiles = pdfFiles.filter((file) => !existingKeys.has(getFileKey(file)))
      return [...currentFiles, ...nextFiles]
    })
    setUploadState(null)
    setError('')
  }

  const removeFile = (fileToRemove) => {
    setFiles((currentFiles) => currentFiles.filter((file) => getFileKey(file) !== getFileKey(fileToRemove)))
    setUploadState(null)
  }

  const uploadFiles = async () => {
    if (!files.length) return null

    setIsUploading(true)
    setError('')

    try {
      const formData = new FormData()
      files.forEach((file) => formData.append('files', file))

      const response = await fetch(`${API_BASE_URL}/upload`, {
        method: 'POST',
        body: formData,
      })

      if (!response.ok) {
        throw new Error(`Upload failed with status ${response.status}`)
      }

      const data = await response.json()
      setUploadState(data)
      return data
    } catch (uploadError) {
      setError(uploadError.message || 'Could not upload the selected PDFs.')
      return null
    } finally {
      setIsUploading(false)
    }
  }

  const askQuestion = async (event) => {
    event.preventDefault()

    const trimmedQuestion = question.trim()
    if (!trimmedQuestion || !files.length) return

    const userMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content: trimmedQuestion,
    }

    setMessages((currentMessages) => [...currentMessages, userMessage])
    setQuestion('')
    setIsAnswering(true)
    setError('')

    try {
      const activeUploadState = uploadState || (await uploadFiles())

      if (!activeUploadState) {
        setIsAnswering(false)
        return
      }

      const response = await fetch(`${API_BASE_URL}/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          question: trimmedQuestion,
          session_id: activeUploadState.session_id,
          document_id: activeUploadState.document_id,
          file_ids: activeUploadState.file_ids,
        }),
      })

      if (!response.ok) {
        throw new Error(`Chat request failed with status ${response.status}`)
      }

      const data = await response.json()
      const answer = data.answer || data.message || 'I received a response, but it did not include an answer field.'

      setMessages((currentMessages) => [
        ...currentMessages,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: answer,
        },
      ])
    } catch (chatError) {
      setError(chatError.message || 'Could not send the question to the API.')
      setMessages((currentMessages) => [
        ...currentMessages,
        {
          id: crypto.randomUUID(),
          role: 'assistant',
          content: 'The API request failed. Check that FastAPI is running and that /upload and /chat match the frontend contract.',
        },
      ])
    } finally {
      setIsAnswering(false)
      requestAnimationFrame(() => chatEndRef.current?.scrollIntoView({ behavior: 'smooth' }))
    }
  }

  return (
    <main className="app-shell">
      <section className="workspace" aria-label="PDF chatbot workspace">
        <aside className="sidebar" aria-label="Document controls">
          <div className="brand-block">
            <div className="brand-mark">PDF</div>
            <div>
              <h1>PDF Chatbot</h1>
              <p>Upload documents and query your FastAPI RAG service.</p>
            </div>
          </div>

          <div
            className={`dropzone ${isDragging ? 'dropzone-active' : ''}`}
            onDragOver={(event) => {
              event.preventDefault()
              setIsDragging(true)
            }}
            onDragLeave={() => setIsDragging(false)}
            onDrop={(event) => {
              event.preventDefault()
              setIsDragging(false)
              addFiles(event.dataTransfer.files)
            }}
          >
            <UploadIcon />
            <strong>Drop PDF files here</strong>
            <span>or browse from your device</span>
            <button type="button" className="secondary-button" onClick={() => fileInputRef.current?.click()}>
              Choose PDFs
            </button>
            <input
              ref={fileInputRef}
              className="visually-hidden"
              type="file"
              accept="application/pdf,.pdf"
              multiple
              onChange={(event) => addFiles(event.target.files)}
            />
          </div>

          <div className="file-panel">
            <div className="panel-heading">
              <span>Files</span>
              <span>{files.length ? `${files.length} selected` : 'None selected'}</span>
            </div>

            <div className="file-list">
              {files.length === 0 ? (
                <p className="empty-state">Your selected PDFs will appear here.</p>
              ) : (
                files.map((file) => (
                  <div className="file-row" key={getFileKey(file)}>
                    <FileIcon />
                    <div>
                      <strong>{file.name}</strong>
                      <span>{formatBytes(file.size)}</span>
                    </div>
                    <button
                      type="button"
                      className="icon-button"
                      aria-label={`Remove ${file.name}`}
                      title={`Remove ${file.name}`}
                      onClick={() => removeFile(file)}
                    >
                      <TrashIcon />
                    </button>
                  </div>
                ))
              )}
            </div>

            <div className="file-summary">
              <span>Total size</span>
              <strong>{formatBytes(totalSize)}</strong>
            </div>
          </div>

          {error ? <p className="error-message">{error}</p> : null}
        </aside>

        <section className="chat-panel" aria-label="Chat">
          <header className="chat-header">
            <div>
              <span className="eyebrow">Document Q&A</span>
              <h2>Ask questions from your PDFs</h2>
            </div>
            <div className={`status-pill ${uploadState ? 'ready' : ''}`}>
              {uploadState ? 'Indexed for this session' : 'Waiting for upload'}
            </div>
          </header>

          <div className="messages" aria-live="polite">
            {messages.map((message) => (
              <article className={`message ${message.role}`} key={message.id}>
                <span>{message.role === 'user' ? 'You' : 'Assistant'}</span>
                <p>{message.content}</p>
              </article>
            ))}

            {(isUploading || isAnswering) && (
              <article className="message assistant">
                <span>Assistant</span>
                <p>{isUploading ? 'Uploading PDFs to FastAPI...' : 'Reading the documents and preparing an answer...'}</p>
              </article>
            )}
            <div ref={chatEndRef} />
          </div>

          <form className="composer" onSubmit={askQuestion}>
            <textarea
              value={question}
              placeholder="Ask something like: What are the main takeaways from this document?"
              onChange={(event) => setQuestion(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault()
                  askQuestion(event)
                }
              }}
              rows={2}
            />
            <button type="submit" className="send-button" aria-label="Send question" title="Send question" disabled={!canAsk}>
              <SendIcon />
            </button>
          </form>
        </section>
      </section>
    </main>
  )
}

export default App
