import { useClassifyTestPhoto } from '@/features/test/api'
import { ClassificationResult } from '@/features/test/ClassificationResult'
import { PhotoDropZone } from '@/features/test/PhotoDropZone'
import { ModelInUseCard } from '@/shared/components/ModelInUseCard'
import { Alert, AlertDescription, AlertTitle } from '@/shared/components/ui/alert'
import { Spinner } from '@/shared/components/ui/spinner'

export function TestPage() {
  const classify = useClassifyTestPhoto()

  return (
    <div className="flex flex-col gap-4">
      {/* Cabeçalho */}
      <div className="flex flex-col gap-1">
        <h1 className="font-heading text-xl font-semibold">Testar</h1>
        <p className="text-sm text-muted-foreground">
          Classifique uma foto para conferir o modelo e o prompt antes de um lote.
        </p>
      </div>

      {/* Modelo e prompt em uso */}
      <ModelInUseCard />

      {/* Foto */}
      <PhotoDropZone disabled={classify.isPending} onPhoto={(file) => classify.mutate(file)} />

      {classify.isPending && (
        <p className="flex items-center gap-2 text-sm text-muted-foreground">
          <Spinner />
          Classificando. Se o servidor estiver carregando o modelo, pode levar alguns minutos.
        </p>
      )}
      {classify.error && (
        <Alert variant="destructive">
          <AlertTitle>Não foi possível classificar a foto</AlertTitle>
          <AlertDescription>{classify.error.message}</AlertDescription>
        </Alert>
      )}
      {classify.data && !classify.isPending && <ClassificationResult result={classify.data} />}
    </div>
  )
}
