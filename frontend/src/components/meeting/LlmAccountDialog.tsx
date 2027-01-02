import { useState } from "react";
import { Loader2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  forgetLlmAccount,
  LLM_PROVIDERS,
  readLlmAccount,
  saveLlmAccount,
  type LlmAccount,
  type LlmProvider,
} from "@/lib/llm-account";
import { getLlmModels } from "@/services/meetingService";

interface LlmAccountDialogProps {
  onClose: () => void;
  onSaved: (account: LlmAccount) => void;
}

/** Mounted only while it is open, so it always starts from what is stored. */
export function LlmAccountDialog({ onClose, onSaved }: LlmAccountDialogProps) {
  const [stored] = useState(readLlmAccount);
  const [provider, setProvider] = useState<LlmProvider>(stored?.provider ?? "gemini");
  const [apiKey, setApiKey] = useState(stored?.api_key ?? "");
  const [model, setModel] = useState(stored?.model ?? "");
  const [models, setModels] = useState<string[]>([]);
  const [loadingModels, setLoadingModels] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleLoadModels = async () => {
    setLoadingModels(true);
    setError(null);
    const result = await getLlmModels({ provider, api_key: apiKey.trim() });
    setLoadingModels(false);
    if (result.success && result.data) setModels(result.data);
    else setError(result.error ?? "Không lấy được danh sách model.");
  };

  const handleSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    const account = { provider, api_key: apiKey.trim(), model: model.trim() };
    saveLlmAccount(account);
    onSaved(account);
  };

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent>
        <form onSubmit={handleSubmit} className="space-y-4">
          <DialogHeader>
            <DialogTitle>API và model để tóm tắt</DialogTitle>
            <DialogDescription>
              Verba dùng API của chính bạn. Khoá chỉ lưu trong trình duyệt này, được gửi kèm mỗi lần tóm
              tắt và máy chủ không lưu lại. Chi phí tính vào tài khoản API của bạn.
            </DialogDescription>
          </DialogHeader>

          <div className="space-y-2">
            <Label htmlFor="llm-provider">Nhà cung cấp</Label>
            <Select
              value={provider}
              onValueChange={(value) => {
                setProvider(value as LlmProvider);
                // A key or a model of one provider means nothing to another.
                setApiKey("");
                setModel("");
                setModels([]);
                setError(null);
              }}
            >
              <SelectTrigger id="llm-provider">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {Object.entries(LLM_PROVIDERS).map(([id, { name }]) => (
                  <SelectItem key={id} value={id}>
                    {name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>

          <div className="space-y-2">
            <Label htmlFor="llm-key">API key</Label>
            <Input
              id="llm-key"
              type="password"
              autoComplete="off"
              required
              maxLength={500}
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
            />
            <a
              href={LLM_PROVIDERS[provider].keyPage}
              target="_blank"
              rel="noreferrer"
              className="text-sm text-primary underline"
            >
              Lấy key của {LLM_PROVIDERS[provider].name}
            </a>
          </div>

          <div className="space-y-2">
            <Label htmlFor="llm-model">Model</Label>
            <div className="flex gap-2">
              <Input
                id="llm-model"
                list="llm-models"
                required
                maxLength={200}
                placeholder="Chọn hoặc gõ tên model"
                value={model}
                onChange={(event) => setModel(event.target.value)}
              />
              <datalist id="llm-models">
                {models.map((name) => (
                  <option key={name} value={name} />
                ))}
              </datalist>
              <Button
                type="button"
                variant="outline"
                disabled={!apiKey.trim() || loadingModels}
                onClick={handleLoadModels}
                className="gap-2"
              >
                {loadingModels && <Loader2 className="h-4 w-4 animate-spin" />}
                Tải danh sách
              </Button>
            </div>
            <p className="text-sm text-muted-foreground" aria-live="polite">
              {models.length > 0 && `Có ${models.length} model, bấm vào ô Model để chọn.`}
            </p>
          </div>

          {error && (
            <p role="alert" className="break-words text-sm text-destructive">
              {error}
            </p>
          )}

          <DialogFooter className="gap-2">
            {stored && (
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  forgetLlmAccount();
                  onClose();
                }}
              >
                Xoá khoá khỏi trình duyệt
              </Button>
            )}
            <Button type="submit">Lưu</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
