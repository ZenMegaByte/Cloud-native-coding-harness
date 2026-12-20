{{- define "prprdk.secure" -}}
allowPrivilegeEscalation: false
readOnlyRootFilesystem: true
capabilities:
  drop: ["ALL"]
{{- end }}

{{- define "prprdk.user" -}}
runAsNonRoot: true
runAsUser: 10001
runAsGroup: 10001
seccompProfile:
  type: RuntimeDefault
{{- end }}

{{- define "prprdk.database" -}}
- name: PRPRDK_DATABASE_URL
  valueFrom:
    secretKeyRef:
      name: {{ .Values.secret }}
      key: database-url
{{- end }}

{{- define "prprdk.executor" -}}
- name: PRPRDK_EXECUTOR_GRPC_ADDR
  value: "127.0.0.1:50051"
- name: PRPRDK_EXECUTOR_GRPC_TOKEN
  valueFrom:
    secretKeyRef:
      name: {{ .Values.secret }}
      key: grpc-token
{{- end }}

{{- define "prprdk.resources" -}}
requests: {cpu: 50m, memory: 96Mi, ephemeral-storage: 16Mi}
limits: {cpu: 500m, memory: 384Mi, ephemeral-storage: 128Mi}
{{- end }}

{{- define "prprdk.wait" -}}
- name: wait-for-database
  image: {{ .root.Values.controlImage | quote }}
  imagePullPolicy: Never
  securityContext:
    {{- include "prprdk.secure" .root | nindent 4 }}
  resources:
    {{- include "prprdk.resources" .root | nindent 4 }}
  env:
    {{- include "prprdk.database" .root | nindent 4 }}
  command:
    - python
    - -c
    - |
      import os, time
      from sqlalchemy import text
      from sqlalchemy.exc import SQLAlchemyError
      from prprdk_api.database import create_database_engine
      engine = create_database_engine(os.environ["PRPRDK_DATABASE_URL"])
      for _ in range(45):
          try:
              with engine.connect() as db:
                  db.execute(text("{{ .query }}"))
              break
          except SQLAlchemyError:
              time.sleep(2)
      else:
          raise SystemExit("Database startup deadline reached")
{{- end }}
