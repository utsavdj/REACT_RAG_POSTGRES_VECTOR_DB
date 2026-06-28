import { useRef, useState } from 'react'
import { toast } from 'sonner'
import { clearDocuments, uploadDocuments } from '../api'
import { useConfig } from '../App'

const ACCEPTED = '.pdf,.txt,.docx,.doc'

export default function Upload() {
  const { config } = useConfig()

  const [files, setFiles] = useState<File[]>([])
  const [uploading, setUploading] = useState(false)

  const [clearConfirm, setClearConfirm] = useState(false)
  const [clearing, setClearing] = useState(false)

  const inputRef = useRef<HTMLInputElement>(null)

  if (!config.connected) {
    return (
      <div className="text-slate-500 text-center py-12 px-8 text-[0.95rem] m-auto leading-[1.8]">
        Configure the sidebar and click <strong>Connect</strong> to get started.
      </div>
    )
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    setFiles(Array.from(e.target.files ?? []))
  }

  function handleDrop(e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault()
    const dropped = Array.from(e.dataTransfer.files).filter((f) =>
      /\.(pdf|txt|docx|doc)$/i.test(f.name),
    )
    setFiles(dropped)
  }

  async function handleUpload() {
    setUploading(true)
    try {
      const result = await uploadDocuments(
        files,
        config.githubToken,
        config.connectionString,
      )
      toast.success(
        `Stored ${result.chunk_count} chunks from ${result.processed_files.length} file(s): ${result.processed_files.join(', ')}`,
      )
      setFiles([])
      if (inputRef.current) inputRef.current.value = ''
    } catch (err) {
      toast.error((err as Error).message)
    } finally {
      setUploading(false)
    }
  }

  async function handleClear() {
    setClearing(true)
    try {
      await clearDocuments(config.githubToken, config.connectionString)
      toast.success('All documents cleared.')
      setClearConfirm(false)
    } catch (err) {
      toast.error((err as Error).message)
    } finally {
      setClearing(false)
    }
  }

  return (
    <div className="p-8 flex flex-col gap-5 overflow-y-auto h-full">
      <h2 className="text-xl font-bold">Upload Documents</h2>
      <p className="text-slate-500 text-sm">Supported formats: PDF, TXT, DOCX · Each upload appends to the store.</p>

      <div
        className="border-2 border-dashed border-slate-200 rounded-lg py-8 px-6 text-center cursor-pointer text-slate-500 text-[0.9rem] transition-[border-color,background] duration-150 hover:border-indigo-600 hover:bg-indigo-50"
        onDrop={handleDrop}
        onDragOver={(e) => e.preventDefault()}
        onClick={() => inputRef.current?.click()}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPTED}
          className="hidden"
          aria-label="Upload files"
          onChange={handleFileChange}
        />
        {files.length === 0 ? (
          <p>Drag &amp; drop files here, or click to browse</p>
        ) : (
          <ul className="list-none flex flex-col gap-1 text-left">
            {files.map((f) => (
              <li key={f.name} className="text-sm text-slate-800 bg-slate-50 rounded px-2.5 py-1">{f.name}</li>
            ))}
          </ul>
        )}
      </div>

      <button
        className="px-[1.1rem] py-2 bg-indigo-600 text-white rounded-lg text-sm font-semibold cursor-pointer transition-[background,opacity] duration-150 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed w-fit"
        onClick={handleUpload}
        disabled={uploading || files.length === 0}
      >
        {uploading ? 'Processing…' : '⚙️ Process & Store'}
      </button>

      <hr className="border-0 border-t border-slate-200" />

      <details className="border border-red-200 rounded-lg bg-red-50">
        <summary className="py-3 px-4 cursor-pointer font-semibold text-red-500 select-none text-[0.9rem]">🗑️ Clear all documents</summary>
        <div className="px-4 pb-4 flex flex-col gap-3">
          <p className="text-slate-500 text-sm">
            Permanently deletes all documents from the vector database and the uploads
            folder. This cannot be undone.
          </p>
          <label className="flex items-center gap-2 text-sm cursor-pointer">
            <input
              type="checkbox"
              checked={clearConfirm}
              onChange={(e) => setClearConfirm(e.target.checked)}
            />
            I understand, delete everything
          </label>
          <button
            className="px-[1.1rem] py-2 bg-red-500 text-white rounded-lg text-sm font-semibold cursor-pointer transition-[background,opacity] duration-150 hover:bg-red-600 disabled:opacity-50 disabled:cursor-not-allowed w-fit"
            disabled={!clearConfirm || clearing}
            onClick={handleClear}
          >
            {clearing ? 'Clearing…' : '🗑️ Clear all documents'}
          </button>

        </div>
      </details>

      <details className="border border-slate-200 rounded-lg">
        <summary className="py-3 px-4 cursor-pointer font-semibold text-slate-700 select-none text-[0.9rem]">
          💡 Tips
        </summary>
        <ul className="px-4 pb-4 pt-1 flex flex-col gap-2 text-sm text-slate-600 list-disc list-inside marker:text-indigo-400">
          <li>
            <strong>Chunk size:</strong> Documents are split into 500-character chunks with 50-character overlap,
            balancing retrieval precision with context richness.
          </li>
          <li>
            <strong>Incremental uploads:</strong> Each upload <em>appends</em> to the existing vector store.
            Upload new files at any time without losing previously stored documents.
          </li>
          <li>
            <strong>Supported formats:</strong> PDF, plain text (<code className="bg-slate-100 px-1 rounded">.txt</code>),
            and Word documents (<code className="bg-slate-100 px-1 rounded">.docx</code> /&nbsp;
            <code className="bg-slate-100 px-1 rounded">.doc</code>).
          </li>
          <li>
            <strong>Embeddings:</strong> Documents are embedded using OpenAI{' '}
            <code className="bg-slate-100 px-1 rounded">text-embedding-3-small</code> via the GitHub Models
            endpoint. Ensure your token has <strong>Models: Read-only</strong> access.
          </li>
          <li>
            <strong>HNSW index:</strong> An HNSW index is automatically built after each upload for fast
            approximate nearest-neighbour search. Parameters: <code className="bg-slate-100 px-1 rounded">m=16</code>,{' '}
            <code className="bg-slate-100 px-1 rounded">ef_construction=64</code>.
          </li>
          <li>
            <strong>Search quality:</strong> At query time,{' '}
            <code className="bg-slate-100 px-1 rounded">hnsw.ef_search=40</code> is used. Increase this in{' '}
            <code className="bg-slate-100 px-1 rounded">rag_backend._make_engine()</code> for higher recall at
            the cost of slightly slower queries.
          </li>
          <li>
            <strong>Clearing documents:</strong> Use the panel above to wipe the vector database and uploads
            folder. The HNSW index is recreated automatically on the next upload.
          </li>
        </ul>
      </details>
    </div>
  )
}
