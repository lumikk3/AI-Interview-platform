package com.zhongyue.interview.repository;

import com.zhongyue.interview.data.Candidates;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.Optional;

public interface CandidatesRepository extends JpaRepository<Candidates, Long> {

    Optional<Candidates> findFirstByName(String name);

    boolean existsByName(String name);
}
