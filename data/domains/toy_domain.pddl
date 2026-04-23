;;; Domain for the toy problem created by Vicenc, used for the LM4Plan Workshop paper
;;; We use a single dummy object for the actions (since arity-0 actions may result in parsing issues)
;;; We also add a dummy predicate t (for true) that is always true, since every action needs to have
;;; a non-empty precondition due to the parser used

(define (domain toy_domain)
  (:requirements :strips :typing :negative-preconditions)
  (:types object)
  (:predicates 
        (p)
        (q)
        (r)
		(t))

  (:action a
	     :parameters (?x - object)
	     :precondition (and (p) (r))
	     :effect
	     (and (not (p))
		   (not (r))
		   (q))
  )

  (:action b
	     :parameters (?x - object)
	     :precondition (and (q) (r))
	     :effect
	     (and (not (q))
		   (not (r))
		   (p))
  )
 
  (:action c
	     :parameters (?x - object)
	     :precondition (and (t))
	     :effect
	     (and (r))
  )
)