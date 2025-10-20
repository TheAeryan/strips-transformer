(define (domain learned_domain)

 (:predicates
 	(p1)
 	(p2)
 	(p3)
 	(p4)
 	(p5)
 	(p6)
 )

 (:action board(0_1)
 	:parameters ()
 	:precondition (and
 		(p2)
 		(p5)
 		(p6))
 	:effect (and
 		(p3)
 		(p6)
 		(not (p2))
 		(not (p4)))
 )

 (:action board(0_2)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p4))
 	:effect (and
 		(p1)
 		(p2)
 		(p3)
 		(p4)
 		(not (p6)))
 )

 (:action debark(0_1)
 	:parameters ()
 	:precondition (and
 		(p3)
 		(p5))
 	:effect (and
 		(p2)
 		(p5)
 		(p6)
 		(not (p1))
 		(not (p3))
 		(not (p4)))
 )

 (:action debark(0_2)
 	:parameters ()
 	:precondition (and
 		(p1)
 		(p2)
 		(p3))
 	:effect (and
 		(p4)
 		(not (p2))
 		(not (p3)))
 )

 (:action sail(1_2)
 	:parameters ()
 	:precondition (and
 		(p5))
 	:effect (and
 		(p1)
 		(p2)
 		(not (p5)))
 )

 (:action sail(2_1)
 	:parameters ()
 	:precondition (and
 		(p1))
 	:effect (and
 		(p5)
 		(not (p1)))
 )

)