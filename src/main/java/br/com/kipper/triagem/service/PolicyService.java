package br.com.kipper.triagem.service;

import br.com.kipper.triagem.domain.Models.*;
import br.com.kipper.triagem.domain.DomainException;
import br.com.kipper.triagem.persistence.Store;
import org.springframework.dao.DuplicateKeyException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class PolicyService {
    private final Store store;
    public PolicyService(Store store) { this.store=store; }
    @Transactional
    public Policy save(String id,PolicyInput input) {
        // Serialize catalogue edits, including concurrent attempts to use the same display name.
        store.jdbc().queryForList("SELECT id FROM policies WHERE id='billing' FOR UPDATE");
        String subject = input.subject().strip();
        var catalogue = store.policies();
        var existing = id == null ? null : catalogue.stream().filter(p -> p.id().equals(id)).findFirst()
            .orElseThrow(() -> new DomainException(404,"Categoria não encontrada"));
        boolean duplicate = catalogue.stream().anyMatch(p -> p.active() && !p.id().equals(id)
            && p.subject().strip().equalsIgnoreCase(subject));
        if (duplicate) throw new DomainException(409,"Já existe uma categoria ativa com esse nome.");
        Category category = existing == null ? input.category() : existing.category();
        if (category == null) category = new Category("CAT_" + Store.id().replace("-", "").substring(0,16));
        if (existing != null && input.category() != null && !category.equals(input.category()))
            throw new DomainException(422,"O identificador da categoria não pode mudar.");
        Team required = switch(category.name()) {
            case "BILLING" -> Team.FINANCE;
            case "TECHNICAL" -> Team.TECHNICAL;
            case "OTHER" -> Team.REVIEW;
            default -> input.team();
        };
        if (input.team() != required) throw new DomainException(422,"Equipe incompatível com a categoria padrão.");
        try {
            if(id==null) {
                store.jdbc().update("INSERT INTO policies VALUES (?,?,?,?,?,1,TRUE)",Store.id(),category.name(),subject,input.rule(),input.team().name());
            } else {
                if(input.expectedVersion()==null) throw new DomainException(400,"Informe expectedVersion");
                if(store.jdbc().update("UPDATE policies SET category=?,subject=?,rule_text=?,team=?,version=version+1,active=TRUE WHERE id=? AND version=?",
                    category.name(),subject,input.rule(),input.team().name(),id,input.expectedVersion())!=1)
                    throw new DomainException(409,"Política alterada ou inexistente; recarregue");
            }
        } catch (DuplicateKeyException e) { throw new DomainException(409,"Já existe política para essa categoria; edite ou reative a existente"); }
        return store.policy(category);
    }
    public void remove(String id,int version) {
        if(store.jdbc().update("UPDATE policies SET active=FALSE,version=version+1 WHERE id=? AND version=? AND active=TRUE",id,version)!=1)
            throw new DomainException(409,"Política alterada, inexistente ou já removida");
    }
}
